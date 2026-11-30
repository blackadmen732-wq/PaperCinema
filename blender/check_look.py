# THE LOOK, MEASURED on the character the films render.
#
#   B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
#   $B -b -P blender/check_look.py -- --recipe library/character-recipes/ronin-reference.json --out DIR
#   python3 tools/look_check.py DIR            # the numbers, a 4-view sheet, exit 1 if the look regressed
#
# Renders four views of one recipe twice over nothing (transparent film, so the silhouette is the
# alpha channel and not a guess about a background colour):
#   flat-*.png   neutral studio light: SHAPE and SURFACE are judged here, where nothing is hidden
#   lit-*.png    the film's own light (look.stage + look.rims + look.grade): the LIGHT is judged here
# and writes mesh.json with what only the mesh knows: face count, and how much of the fold attribute
# is pinned at 0 or 1 (a pinned attribute is a two-value mask, not a gradient).
#
# Why a render and not a grep (pc-measure rule 6): whether the face glows, whether the eyes are the
# brightest thing, whether there is red on the figure and whether the hem is wider than the shoulders
# are facts about PIXELS. tools/look_check.py reads them off these images.
import json
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'character'))
sys.path.insert(0, os.path.join(HERE, 'world'))
sys.path.insert(0, HERE)
import modular_builder as MB            # noqa: E402
import look                             # noqa: E402
import paper_materials as pm            # noqa: E402
from render_engine import setup_render  # noqa: E402

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


out = os.path.abspath(arg('out', 'output/look'))
os.makedirs(out, exist_ok=True)
res = arg('res', '300x520')
passes = arg('passes', 'flat,lit').split(',')

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
recipe = MB.load_recipe(os.path.abspath(arg('recipe', 'library/character-recipes/ronin-reference.json')))
ch = MB.build(recipe, pose=arg('pose', recipe.get('pose', 'neutral')),
              pose_overrides=None if arg('pose') else recipe.get('pose_overrides'))
center, height = MB.frame(ch['objects'])

# ---- what only the mesh knows
faces = sum(len(o.data.polygons) for o in ch['objects'])
tot = pinned = 0
for o in ch['objects']:
    at = o.data.attributes.get(pm.FOLD_ATTR)
    if not at:
        continue
    for d in at.data:
        tot += 1
        pinned += d.value < 0.02 or d.value > 0.98
json.dump({'recipe': recipe.get('id'), 'faces': faces, 'objects': len(ch['objects']),
           'fold_vertices': tot, 'fold_pinned': pinned, 'height_m': round(height, 3)},
          open(os.path.join(out, 'mesh.json'), 'w'), indent=1)
print(f'[look] {recipe.get("id")}: {faces} faces, fold attribute pinned on {pinned}/{tot} vertices')

x, y = (int(v) for v in res.split('x'))
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = x, y, 100
sc.render.film_transparent = True
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGBA'
setup_render(sc, engine=arg('engine'), quality=arg('quality', 'check'))
dist = float(arg('dist', 0) or height * 2.75)
eye = float(arg('eye', 1.15))            # a film camera sits at chest height or below, not at the hat

for kind in passes:
    for o in [o for o in sc.objects if o.type == 'LIGHT' and not o.name.startswith('PC_lamp')] + \
            [o for o in sc.objects if o.name.startswith(('PC_Stage', 'PC_RimPivot'))]:
        bpy.data.objects.remove(o, do_unlink=True)
    if kind == 'flat':
        MB.studio(sc, 'neutral')
        sc.use_nodes = False
        sc.view_settings.use_curve_mapping = False
        try:
            sc.view_settings.look = 'None'
        except Exception:
            pass
    for nm, deg in MB.VIEWS:
        a = math.radians(deg)
        cam = MB.camera(sc, (-math.sin(a) * dist, -math.cos(a) * dist, eye), center, float(arg('lens', 70)))
        if kind == 'lit':
            for o in [o for o in sc.objects if o.name.startswith(('PC_rim_', 'PC_RimPivot', 'PC_Stage', 'PC_Moon')) or o.name == 'L' or o.name.startswith('L.')]:
                bpy.data.objects.remove(o, do_unlink=True)
            if arg('lit', 'film') == 'studio':       # the old default, for a before/after
                MB.studio(sc, 'cinematic')
            else:
                look.light_film(sc, {'c': ch['rig']}, cam, has_set=False)
            fl = bpy.data.objects.get('PC_StageFloor')
            if fl:
                fl.hide_render = True            # transparent film: the figure only
        MB.render(sc, os.path.join(out, f'{kind}-{nm}.png'))
        bpy.data.objects.remove(cam, do_unlink=True)
print('[look] wrote', out)
