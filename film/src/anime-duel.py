#!/usr/bin/env python3
"""ANIME DUEL: a 20-30 s duel built from the anime-fight research (docs/ANIME-FIGHTS.md), as PHRASES (docs/FIGHT.md):
  section 1  a still face-off in the wind (the held stillness before the burst)
  section 2  an escalating exchange: clashes, a flurry, a feint and a late parry, a leap cut, a knock-down and get-up
  section 3  the decisive dash-through cut (they pass, a beat of nothing, the loser falls), slow motion on the cut
Kojiro (hero, kojiro-ai2) against Musashi (target, musashi-ai), on the Ganryujima beach's flat duel ground. The camera is
the fight camera ("camera": "auto"): wide face-offs, a cut on every exchange, ramps and whip pans from the plan.

    python3 film/src/anime-duel.py              # writes film/anime-duel.json and compiles the fight
    node engine/validate.mjs film/anime-duel.json && node tools/footslide.mjs film/anime-duel.json
    node tools/timeline.mjs film/anime-duel.json && node tools/fight.mjs film/anime-duel.json --verify
    RENDER_CHUNK=25 tools/film.sh film/anime-duel.json --set ganryujima-beach --workers 2 --skip-audit --res 270x480
"""
import json, math, os, subprocess

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO, 'film', os.environ.get('DUEL_OUT', 'anime-duel.json'))   # DUEL_OUT / DUEL_PHRASES: a short test film
A0, B0 = (-1.6, 0.0), (2.2, 0.0)


def face(a, b):
    return round(math.atan2(b[0] - a[0], b[1] - a[1]), 4)


PHRASES = [
    # ---- 1. the still face-off in the wind
    {'do': 'face-off', 'dur': 1.8, 'gap': 3.0, 'circle': 0.55, 'note': 'they circle, measuring the distance'},
    {'do': 'pause', 'dur': 1.5, 'note': 'stillness: only the wind moves (the held beat before the burst)'},
    {'do': 'reset', 'dur': 0.8, 'gap': 3.4, 'note': 'a half-step: the feet are set down again after the stillness'},
    # ---- 2. the exchange, escalating
    {'do': 'exchange', 'by': 'b', 'attack': 'kesa-giri', 'result': 'clash', 'note': 'Musashi tests him'},
    {'do': 'flurry', 'note': 'the flurry: five blows in about three seconds', 'blows': [
        {'by': 'b', 'attack': 'kesa-giri'}, {'by': 'a', 'attack': 'gyaku-kesa'}, {'by': 'b', 'attack': 'rising-cut'},
        {'by': 'a', 'attack': 'kesa-giri'}, {'by': 'b', 'attack': 'gyaku-kesa'}]},
    {'do': 'pause', 'dur': 0.7},
    {'do': 'exchange', 'by': 'a', 'attack': 'kiri-oroshi', 'result': 'feint', 'note': 'a feint high: Musashi takes the bait'},
    {'do': 'exchange', 'by': 'a', 'attack': 'yoko-giri', 'result': 'late', 'answer': 'parry-left', 'ink': True, 'note': 'the real cut low: his block comes late'},
    {'do': 'reset', 'dur': 1.0, 'gap': 3.6},
    {'do': 'exchange', 'by': 'a', 'attack': 'leap-cut', 'result': 'hit', 'answer': 'knock-flight', 'note': 'the aerial leap cut: Musashi is knocked down'},
    {'do': 'get-up', 'who': 'b', 'note': 'he gets up'},
    # ---- 3. the decisive dash-through
    {'do': 'reset', 'dur': 1.2, 'gap': 4.4},
    {'do': 'face-off', 'dur': 1.6, 'gap': 4.4, 'circle': 0.0, 'note': 'stillness before the end'},
    {'do': 'dash-through', 'by': 'a', 'pause': 0.5, 'charge': 0.42, 'hold': 1.0, 'run': 1.0, 'fall': 'kneel', 'note': 'they pass; a beat of nothing; Musashi falls'},
]

if os.environ.get('DUEL_PHRASES'):
    PHRASES = PHRASES[:int(os.environ['DUEL_PHRASES'])]

film = {
    'title': 'Anime duel: a duel built from the anime-fight research',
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
    'fights': [{'id': 'duel', 'a': 'hero', 'b': 'target', 't': 0.4, 'camera': 'auto', 'phrases': PHRASES}],
    'paperSurface': {'angle': 36.0, 'ink': 0.85, 'width': 0.003, 'light': 0.55, 'mottle': 0.12, 'mottle_scale': 7.0, 'ao': 0.35},
    'wind': {'to': [0.15, -1.0], 'strength': 3.2, 'gust': 0.6, 'seed': 2},
    'cameraOpts': {'solver': 2, 'aperture': 4.0},
    'effects': {'dof': 4.0, 'motionBlur': 0.5, 'vignette': 0.3, 'postFx': True, 'hitStop': {'min': 2, 'max': 3}, 'contactMinSpeed': 2.0},
    'fade': {'in': 0, 'out': 0.0},
    'sounds': [], 'titles': [],
}
json.dump(film, open(OUT, 'w'), indent=1)
subprocess.run(['node', 'tools/fight.mjs', OUT], cwd=REPO, check=True)
film = json.load(open(OUT))
# film time runs LONGER than the fight's own clock: the hit-stops and the two slow-motion ramps of the dash-through add
# ~1.5 s, so end + 0.8 cut the loser's fall off (first render, 29 Nov): end + 3 holds him down for about a second
film['duration'] = round(film['fights'][0]['_end'] + 3.0, 2)
json.dump(film, open(OUT, 'w'), indent=1)
print('-> %s: %.2f s, %d camera beats' % (OUT, film['duration'], len(film.get('camera', []))))

# the environment cut in two: a pine behind the pass is cut by the same stroke and falls after a beat (delayed, like the man)
film = json.load(open(OUT))
row = next(r for r in film['fights'][0]['_plan'] if r['do'] == 'dash-through')
ax, az = row['at']['a']; bx, bz = row['at']['b']
cam = math.atan2(bz - az, -(bx - ax))      # the fight camera's side-on azimuth (side 1)
mx, mz = (ax + bx) / 2, (az + bz) / 2
film.setdefault('props', {})['trees'] = [{'id': 'pine-cut', 'x': round(mx - math.sin(cam) * 2.6, 2), 'z': round(mz - math.cos(cam) * 2.6, 2),
    'height': 3.4, 'color': '#3d5a3a', 'cut': {'t': row['pass'], 'y': 1.2, 'tilt': 14, 'delay': 0.5,
    'dir': [round(-math.sin(cam), 2), 0, round(-math.cos(cam), 2)]}}]
json.dump(film, open(OUT, 'w'), indent=1)
print('tree cut at the pass %.2f s' % row['pass'])
