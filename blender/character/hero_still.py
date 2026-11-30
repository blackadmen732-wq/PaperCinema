"""HERO STILL: two paper fighters in a fight pose, lit and graded the way a film frame is.

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    $B -b -P blender/character/hero_still.py -- --out hero.png [--res 720x1280] [--quality final]
        [--hero ronin-reference --hero-pose hasso] [--foe musashi --foe-pose chudan]
        [--cam 1.25,-3.5,0.78 --look 0.5,0,1.02 --lens 40] [--old-look]

It uses exactly what blender/film_modular.py uses by default - look.stage, look.rims, look.grade,
katana.build, the 'drawn' scabbard and the fist hands - so a still made here is an honest preview of
a film frame's LOOK, without needing a timeline. The sword sits in the right hand by the same
transform engine/figure.js holdInHand() uses. --old-look renders the pre-V2 light (MB.studio
'cinematic' + post()) on whatever recipes are named, for a before/after.
"""
import copy
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', 'world'))
sys.path.insert(0, os.path.join(HERE, '..', 'sets'))
import modular_builder as MB            # noqa: E402
from render_engine import setup_render  # noqa: E402

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


def flag(n):
    return '--' + n in ARGV


def vec(s):
    return Vector([float(v) for v in s.split(',')])


OLD = flag('old-look')
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# the sword in a hand's frame: engine/figure.js holdInHand(), converted three.js -> Blender
A = math.sqrt(0.5)
HOLD = Matrix(((0, 1, 0, 0), (-A, 0, -A, 0), (-A, 0, A, -0.01), (0, 0, 0, 1)))
HOLD = HOLD @ Matrix.Translation((-0.06, 0, 0)) if False else Matrix.Translation(Vector((0, -A, -A)) * 0.06) @ HOLD


def actor(tag, rid, pose, loc, yaw, demonic=False):
    recipe = MB.load_recipe(os.path.join(REPO, 'library', 'character-recipes', rid + '.json'))
    recipe = copy.deepcopy(recipe)
    if not OLD:
        for e in recipe['parts']:
            if e['part'] == 'katana_sheathed':
                e.setdefault('params', {})['drawn'] = True
            elif e['part'] == 'hand_folded':
                e['part'] = 'hand_fist'
    ch = MB.build(recipe, name='PC_' + tag, pose=pose, location=loc, yaw=math.radians(yaw))
    rig = ch['rig']
    if OLD:
        import bmesh
        root = bpy.data.objects.new('KATANA_' + tag, None)
        sc.collection.objects.link(root)
        for cx, lx, ly, lz, col, metal in ((0.455, 0.91, 0.0075, 0.029, (0.80, 0.82, 0.86, 1), 0.9),
                                           (0.0, 0.012, 0.088, 0.088, (0.045, 0.045, 0.055, 1), 0.0),
                                           (-0.165, 0.33, 0.030, 0.038, (0.10, 0.09, 0.12, 1), 0.0)):
            me = bpy.data.meshes.new('k')
            b = bmesh.new()
            bmesh.ops.create_cube(b, size=1.0)
            bmesh.ops.scale(b, vec=(lx, ly, lz), verts=b.verts[:])
            bmesh.ops.translate(b, vec=(cx, 0, 0), verts=b.verts[:])
            b.to_mesh(me)
            b.free()
            m = bpy.data.materials.new('k')
            m.use_nodes = True
            pb = m.node_tree.nodes['Principled BSDF']
            pb.inputs['Base Color'].default_value = col
            pb.inputs['Metallic'].default_value = metal
            me.materials.append(m)
            o = bpy.data.objects.new('k', me)
            sc.collection.objects.link(o)
            o.parent = root
        sword = root
    else:
        import katana
        sword = katana.build('KATANA_' + tag, demonic=demonic)
        sword.rotation_mode = 'XYZ'
    sword.parent = rig.J['rH']
    sword.matrix_parent_inverse = Matrix.Identity(4)
    sword.matrix_basis = HOLD
    return rig


hero = actor('hero', arg('hero', 'ronin-reference'), arg('hero-pose', 'hasso'), vec(arg('hero-at', '0,0,0')),
             float(arg('hero-yaw', 90)))
rigs = {'hero': hero}
if not flag('solo'):
    rigs['foe'] = actor('foe', arg('foe', 'armoured-warrior'), arg('foe-pose', 'chudan'),
                        vec(arg('foe-at', '2.35,1.55,0')), float(arg('foe-yaw', -123)))

cam = MB.camera(sc, vec(arg('cam', '1.25,-3.5,0.78')), vec(arg('look', '0.5,0,1.02')), float(arg('lens', 40)))
if OLD:
    MB.studio(sc, 'cinematic')
else:
    import look
    look.stage(sc)
    for aid, rig in rigs.items():
        look.rims(sc, rig, aid, cam)
setup_render(sc, engine=arg('engine'), quality=arg('quality', 'check'),
             samples=int(arg('samples')) if arg('samples') else None)
if OLD:
    from build_set import post
    post(sc, 0.55, 0.35)
else:
    look.grade(sc, float(arg('bloom', 0.6)), float(arg('vignette', 0.4)))
x, y = (int(v) for v in arg('res', '720x1280').split('x'))
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = x, y, 100
sc.render.image_settings.file_format = 'PNG'
MB.render(sc, os.path.abspath(arg('out', 'output/look/hero.png')))
