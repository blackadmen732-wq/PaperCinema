#!/usr/bin/env python3
"""GESTURES GALLERY: one character on the Ganryujima beach performs every upper-body gesture once, a 0.5 s hold between.

    python3 film/src/gestures-library.py     # the poses + moves (library/)
    python3 film/src/gestures-gallery.py     # -> film/gestures-gallery.json   (+ output/ nothing; the 'index' lists the peaks)
    node engine/validate.mjs film/gestures-gallery.json && node tools/timeline.mjs film/gestures-gallery.json
    python3 tools/motion_check.py gestures-gallery && node tools/footslide.mjs film/gestures-gallery.json

Musashi (recipe musashi-ai) stands still on the duel ground; only the upper body acts. Camera: compose, the upper body.
"""
import importlib.util
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'gestures-gallery.json')
spec = importlib.util.spec_from_file_location('gl', os.path.join(HERE, 'gestures-library.py'))
GL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(GL)

HOLD, LEAD = 0.5, 1.0
FPS = 30
keys = [{'t': 0.0, 'pose': 'g-rest', 'x': 0.0, 'z': 0.0, 'ry': 0.0}]
index = []
t = LEAD
for name in GL.ORDER:
    g = GL.G[name]
    keys.append({'t': round(t, 3), 'move': name, 'note': name})
    index.append({'move': name, 't': round(t, 3), 'end': round(t + GL.duration(g), 3), 'peak': round(t + g['peak'], 3),
                  'peakFrame': int(round((t + g['peak']) * FPS))})
    t += GL.duration(g)
    t += HOLD                       # the move ends in g-rest and the next starts in it: the hold is one pose held
dur = round(t + 0.5, 3)
keys.append({'t': round(t, 3), 'pose': 'g-rest'})

film = {
    'title': 'Gestures gallery: the upper-body acting library, one character on the beach',
    'note': 'every gesture once, 0.5 s apart; same names and timings on every character. Built by film/src/gestures-gallery.py',
    'page': 'engine/motion.html', 'fps': FPS, 'width': 1080, 'height': 1920, 'format': 'vertical',
    'duration': dur, 'mode': 'dawn',
    'motion': {'overlap': True, 'lockFeet': True},
    'stage': {'mark': 'MARK_center', 'origin': True, 'turn': 0},
    'cast': {'hero': {'character': 'musashi', 'face': 'eyes', 'recipe': 'musashi-ai'},
             'target': {'character': 'kojiro', 'face': 'eyes', 'recipe': 'kojiro-ai2', 'hidden': True}},
    'index': index,
    'performances': {
        'hero': {'keys': keys, 'life': [[0, 0.35]]},
        'target': {'keys': [{'t': 0.0, 'pose': 'neutral', 'x': 30.0, 'z': 30.0, 'ry': 0.0}]},
    },
    'paperSurface': {'angle': 36.0, 'ink': 0.85, 'width': 0.003, 'light': 0.55, 'mottle': 0.12, 'mottle_scale': 7.0, 'ao': 0.35},
    'wind': {'to': [0.15, -1.0], 'strength': 3.2, 'gust': 0.6, 'seed': 2},
    'cameraOpts': {'solver': 2, 'aperture': 4.0},
    'effects': {'dof': 4.0, 'motionBlur': 0.5, 'vignette': 0.3, 'postFx': True},
    'fade': {'in': 0, 'out': 0.0},
    'camera': [
        {'t': 0.0, 'rig': 'compose', 'subjects': ['hero'], 'basis': 'facing', 'az0': -25, 'az1': -25, 'elev': 2, 'size': 1.1,
         'screen': [0.5, 0.56], 'fov': 30, 'feel': 'dolly', 'note': 'FRONT: the upper body, the arms and the head'},
    ],
    'sounds': [], 'titles': [],
}
json.dump(film, open(OUT, 'w'), indent=1)
print('->', OUT, '%d gestures, %.2f s, %d frames' % (len(index), dur, round(dur * FPS)))
