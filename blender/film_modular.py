"""FILM_MODULAR: render a film in Blender using the MODULAR PAPER CHARACTER.

  B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
  node tools/timeline.mjs film/sword-mocap.json
  $B -b -t 4 -P blender/film_modular.py -- --film sword-mocap --frames 0-191 --res 540x960

Why this file exists. The project had three character systems and the films used the worst one:
  * engine/figure.js      boxes and flat cards  -> EVERY film rendered so far
  * rig_trellis.py        a TRELLIS glb, one fused mesh whose arms cannot bend -> blender/film_blender.py
  * modular_builder.py    the real paper character: kasa, angular mask, layered kimono, knife-pleated
                          hakama, two-tier sleeves -> stills only, never a film
Every improvement made to the third one (back pleats, blotting, fold darkening) was invisible,
because it never appeared in a render anyone watched. This connects it.

The rig REPLAYS the engine: `tools/timeline.mjs` writes every bone's world transform per frame and
per actor, and `Rig.drive()` puts the 25-bone rig exactly there (empties and deform bones, both keyed).
Nothing is solved twice. `--check-motion` proves it on the deformed mesh (blender/check_motion.py).
"""
import json
import math
import os
import sys

import bpy
from mathutils import Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'character'))
sys.path.insert(0, os.path.join(HERE, 'world'))
sys.path.insert(0, HERE)

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def flag(n):
    return '--' + n in ARGV


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d

import modular_builder as MB                                    # noqa: E402
from render_engine import setup_render                          # noqa: E402

# three.js -> Blender, the same conversion rig_trellis.py uses (v3 / q3)
def v3(p):
    return Vector((p[0], -p[2], p[1]))


def q3(q):
    """three.js quaternion -> Blender, for a BONE: the local axes rotate with the basis too."""
    return Quaternion((q[3], q[0], -q[2], q[1]))


# three.js is y-up and Blender is z-up, which is a +90 degree turn about X: (x, y, z) -> (x, -z, y).
BASIS = Quaternion((0.7071067811865476, 0.7071067811865476, 0.0, 0.0))


def qcam(q):
    """three.js quaternion -> Blender, for a CAMERA.

    Not the same conversion as a bone, and that difference is why the first render came out empty.
    q3 conjugates (B q B-1), which is right for a bone because its local axes are arbitrary and must
    turn with the basis. A camera's local axes already mean the same thing in both programs - both
    look down local -Z with +Y up - so only the world orientation changes: B q, no inverse. Using the
    bone conversion aimed the camera off into empty space while the cast stood correctly behind it.
    """
    return BASIS @ Quaternion((q[3], q[0], q[1], q[2]))


FILM = arg('film', 'sword-mocap')
TL = json.load(open(os.path.join(REPO, 'output', f'{FILM}.timeline.json')))
FPS = TL['clock']['fps'] if isinstance(TL.get('clock'), dict) else 24
FRAMES = TL['frames']
f0, f1 = (int(x) for x in arg('frames', f'0-{len(FRAMES) - 1}').split('-'))
f1 = min(f1, len(FRAMES) - 1)

if arg('set'):
    # A built set (docs/SETS.md). The timeline's world coordinates are kept as they are; the set is
    # expected to be built around the same origin the films use.
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(arg('set')))
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS

# ---------------------------------------------------------------- characters
# One recipe per actor. A film names a character (kojiro, musashi); map it to a recipe, falling
# back to the reference ronin so a new name never stops a render.
RECIPES = {'kojiro': 'ronin-reference', 'musashi': 'armoured-warrior'}
rigs = {}
for a in TL['actors']:
    if a.get('hidden'):
        continue
    # A character with its OWN recipe (library/character-recipes/<character>.json) uses it: that is
    # where library/characters/<character>.json's colours and accessories now live. The table above is
    # only the fallback for a name nobody has dressed yet.
    rid = a.get('character') or ''
    # --cast hero=ronin-reference,foe=musashi dresses an actor in any recipe for one render
    rid = dict(kv.split('=') for kv in arg('cast', '').split(',') if '=' in kv).get(a['id'], rid)
    if not os.path.exists(os.path.join(REPO, 'library', 'character-recipes', rid + '.json')):
        rid = RECIPES.get(a.get('character'), arg('recipe', 'ronin-reference'))
    path = os.path.join(REPO, 'library', 'character-recipes', rid + '.json')
    if not os.path.exists(path):
        path = os.path.join(REPO, 'library', 'character-recipes', 'ronin-reference.json')
    # load_recipe resolves `extends` / swap / add / drop; a bare json.load does not,
    # and the armoured warrior is defined as a diff against the ronin.
    recipe = MB.load_recipe(path)
    if a.get('weapon') and not flag('no-sword'):
        # The sword is in the hands, so it is not ALSO on the hip (every fighter carried two), and
        # the hands that hold it are fists, not open sheets. See part_registry katana_sheathed / hand_fist.
        import copy
        recipe = copy.deepcopy(recipe)
        for e in recipe['parts']:
            if e['part'] == 'katana_sheathed':
                e.setdefault('params', {})['drawn'] = True
            elif e['part'] == 'hand_folded':
                e['part'] = 'hand_fist'
    ch = MB.build(recipe, name='PC_' + a['id'])
    rigs[a['id']] = ch['rig']
    print(f"[film] {a['id']} -> {os.path.basename(path)}")

# ---------------------------------------------------------------- the sword
# NOBODY WAS HOLDING ONE. The only katana in part_registry.py is `katana_sheathed`, which sits on the
# hip; there is no drawn blade part at all. Every rendered fight so far has been two figures swinging
# EMPTY HANDS, with a glowing crescent appearing out of nothing beside them.
#
# The data was never missing. The canonical timeline exports each actor weapon transform every frame
# AND at 4x sub-frame resolution, with the frame written in its own metadata: blade along +x from the
# guard at x = 0, edge toward -y, handle along -x. So the blade is built once in that frame and keyed
# from the timeline, exactly like the camera.
def _flat_mat(nm, rgba, rough, metal=0.0):
    m = bpy.data.materials.new(nm)
    m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    if b:
        b.inputs['Base Color'].default_value = rgba
        b.inputs['Roughness'].default_value = rough
        if 'Metallic' in b.inputs:
            b.inputs['Metallic'].default_value = metal
    return m


def build_katana(name, blade_len=0.91, handle=0.33, demonic=False):
    """A folded-paper katana in the weapon frame: blade +x from the guard, edge -y, handle -x."""
    if not flag('box-sword'):
        # blender/character/katana.py: a ridge, a curve, a point and an edge of light. The three boxes
        # below are kept behind --box-sword only so the old frames can be reproduced for a comparison.
        import katana as _katana
        return _katana.build(name, blade_len, handle, demonic=demonic)
    import bmesh as _bm

    def slab(cx, lx, ly, lz, mat):
        me = bpy.data.meshes.new(name + '_m')
        b = _bm.new()
        _bm.ops.create_cube(b, size=1.0)
        _bm.ops.scale(b, vec=(lx, ly, lz), verts=b.verts[:])
        _bm.ops.translate(b, vec=(cx, 0, 0), verts=b.verts[:])
        b.to_mesh(me)
        b.free()
        o = bpy.data.objects.new(name + '_part', me)
        me.materials.append(mat)
        for pg in me.polygons:
            pg.use_smooth = False
        sc.collection.objects.link(o)
        return o

    steel = _flat_mat(name + '_steel', (0.80, 0.82, 0.86, 1), 0.18, 0.9)
    dark = _flat_mat(name + '_dark', (0.045, 0.045, 0.055, 1), 0.55)
    wrap = _flat_mat(name + '_wrap', (0.10, 0.09, 0.12, 1), 0.72)
    root = bpy.data.objects.new(name, None)
    root.rotation_mode = 'QUATERNION'
    sc.collection.objects.link(root)
    # blade long in x, thin in y (the flat of the sheet), deeper in z (the edge): a katana reads from
    # its silhouette, so it is a touch deeper than it is thick.
    for ob in (slab(blade_len / 2, blade_len, 0.0075, 0.029, steel),
               slab(0.0, 0.012, 0.088, 0.088, dark),
               slab(-handle / 2, handle, 0.030, 0.038, wrap)):
        ob.parent = root
    return root


swords = {}
if not flag('no-sword'):
    for _a in TL['actors']:
        if _a.get('hidden'):
            continue
        _w = _a.get('weapon') or {}
        swords[_a['id']] = build_katana('KATANA_' + _a['id'],
                                        blade_len=_w.get('bladeLen', 0.91), handle=_w.get('handle', 0.33),
                                        demonic=bool(_a.get('demonic')))
    print('[film] %d katana built from the timeline weapon frame' % len(swords))

# ---------------------------------------------------------------- camera
cd = bpy.data.cameras.new('cam')
cam = bpy.data.objects.new('cam', cd)
sc.collection.objects.link(cam)
sc.camera = cam
cam.rotation_mode = 'QUATERNION'
# THE FILM BACK. The timeline's focal_mm is defined on ONE back for the whole project: 36 x 24 mm,
# fitted VERTICALLY (docs/TIMELINE-FORMAT.md 3: focal_mm = 12 / tan(fov / 2), fov being three.js's
# vertical angle). Blender's default is sensor_fit AUTO, which in a 9:16 frame fits the 36 mm side
# to the frame's HEIGHT - so every vertical film was shot 1.5x wider than the engine framed it
# (34 degrees became 49) and the cast came out at two thirds of its intended size: 27% of the frame
# where the preview had 40%. Say which side the focal length is measured against.
cd.sensor_fit = 'VERTICAL'
cd.sensor_height = TL.get('coords', {}).get('camera', {}).get('sensor', {}).get('height', 24)
cd.sensor_width = TL.get('coords', {}).get('camera', {}).get('sensor', {}).get('width', 36)
cd.clip_start, cd.clip_end = 0.05, 400.0

# ---------------------------------------------------------------- bake the timeline
# THE RIG REPLAYS THE ENGINE'S SKELETON; IT DOES NOT SOLVE ITS OWN.
#
# This loop used to call rig.pose(act['pose']) - a second pose solver, ported from engine/figure.js
# when the engine was simpler - and then key only the joint EMPTIES. Two faults, both measured on
# sword-mocap, both invisible to tools/shotsheet.sh because it renders one frame at a time:
#   * the deform bones were set once by sync_bones() and never keyed, so in any multi-frame render
#     the rigid parts moved and the skinned kimono, hakama and sleeves stayed at the last pose baked
#     (vertex error up to 76 cm on the body and 128 cm on a sleeve);
#   * the port had fallen behind the engine: no foot lock, no stride, no soft IK, no left hand on
#     the grip. Left hand 37-43 cm off the handle, planted feet sliding 1.6-2.3 m.
# The canonical timeline carries every bone's WORLD transform for every frame (TIMELINE-FORMAT 5),
# so Rig.drive() puts the rig exactly there and Rig.key() keys empties AND deform bones.
# blender/check_motion.py proves both, on the deformed mesh, without rendering.
BONE_INDEX = {n: i for i, n in enumerate(TL['bones']['order'])}
MISSING = [tb for tb in MB.TIMELINE_BONE.values() if tb not in BONE_INDEX]
if MISSING:
    raise SystemExit(f'[film] the timeline has no bone(s) {MISSING}: re-export it with tools/timeline.mjs')
try:                                    # new keys are linear: the engine has already eased the motion
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
except Exception:
    pass


def drive_actor(rig, act):
    """Put one rig where the timeline says the engine's skeleton is on this frame."""
    bones = act['bones']
    world = {}
    for j, tb in MB.TIMELINE_BONE.items():
        t = bones[BONE_INDEX[tb]]
        world[j] = (v3(t[:3]), q3(t[3:7]))
    return rig.drive(world, sway=(act.get('pose') or {}).get('sway', 0.0))


def bake(a, b):
    """Keyframe the cast, the swords and the camera for timeline frames a..b (Blender frame = n + 1)."""
    for i in range(a, b + 1):
        fr = FRAMES[i]
        n = i + 1                               # ABSOLUTE timeline frame, 1-based
        for aid, rig in rigs.items():
            act = fr['actors'].get(aid)
            if not act or not act.get('bones'):
                continue
            drive_actor(rig, act)
            rig.key(n)
        for _aid, _sw in swords.items():
            _act = fr['actors'].get(_aid)
            if _act and _act.get('weapon'):
                _w = _act['weapon']
                _sw.location = v3(_w[:3])
                _q = q3(_w[3:7])
                if _sw.rotation_quaternion.dot(_q) < 0.0:
                    _q.negate()
                _sw.rotation_quaternion = _q
                _sw.keyframe_insert('location', frame=n)
                _sw.keyframe_insert('rotation_quaternion', frame=n)
        c = fr.get('camera')
        if c and not arg('lookat'):
            cam.location = v3(c['pos'])
            _q = qcam(c['rot'])
            if cam.rotation_quaternion.dot(_q) < 0.0:
                _q.negate()
            cam.rotation_quaternion = _q
            cd.lens = c.get('focal_mm', 40)
            cam.keyframe_insert('location', frame=n)
            cam.keyframe_insert('rotation_quaternion', frame=n)
            cd.keyframe_insert('lens', frame=n)
    # The engine's poses are already eased; Blender re-easing them would double the smoothing and the
    # snap of a cut would soften into a drift. Hold every curve linear between the baked frames.
    obs = [cam, cd] + list(swords.values())
    for rig in rigs.values():
        obs += [rig.rig] + list(rig.J.values())
    for ob in obs:
        ad = getattr(ob, 'animation_data', None)
        act = getattr(ad, 'action', None) if ad else None
        if not act:
            continue
        for fc in getattr(act, 'fcurves', []):
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'


def clear_bake():
    for rig in rigs.values():
        rig.clear_keys()
    for ob in list(swords.values()) + [cam, cd]:
        ob.animation_data_clear()


if flag('check-motion'):
    # blender/check_motion.py runs this file up to here and takes over: it needs the cast, the swords,
    # the camera and bake() exactly as a film gets them, and none of the lights or the render.
    import check_motion
    sys.exit(check_motion.run(globals()))

bake(f0, f1)

# ---------------------------------------------------------------- the paper slash
# blender/world/slash_fx.py has had a finished slash in it for weeks and no film ever had one,
# because nothing imported it. It is driven here from the blade's OWN path in the timeline - the
# weapon transform is exported every frame and at 4x sub-frame resolution precisely so this is
# possible - so a kesa-giri comes out diagonal because the cut was diagonal, not because someone
# typed a tilt. --no-slash turns it off.
if not flag('no-slash'):
    try:
        sys.path.insert(0, os.path.join(HERE, 'world'))
        import slash_fx
        import slash_from_blade as SB
        cuts = SB.add_slashes(TL, FPS, f0, f1, slash_fx,
                              min_speed=float(arg('slash-speed', 5.0)))
        for c in cuts:
            print(f"[film] slash {c['actor']} f{c['f0']}-{c['f1']}  {c['sweep']:+.0f} deg  "
                  f"r={c['radius']} m  {c['speed']} m/s")
        print(f'[film] {len(cuts)} slash(es) from the blade path')
    except Exception as e:
        print(f'[film] slash effect skipped ({type(e).__name__}: {e})')

# ---------------------------------------------------------------- light and render
# studio() takes 'neutral' or 'cinematic' only. 'dawn' fell through and rendered black.
# CINEMATIC by default. `neutral` is the flat studio the character models are audited under - it
# hides nothing, which is what an audit wants and the opposite of what a film wants. A film lit that
# way comes out as two grey figures in a grey void, and that is what every modular render looked
# like until this line. `cinematic` is the Lantern Origami key: dark, the paper glowing from inside.
# Pass --light neutral when you are inspecting a model, not shooting it.
if arg('set'):
    # A set brings its own world, its own sun and its own fighter key/fill/rim (library/sets/*.json
    # "lighting"). studio() REPLACES scene.world and adds three area lamps, so calling it here threw
    # away the set's sky and mist and then put a lamp in shot - the blown white rectangle in the
    # middle of the bamboo-forest test. Inside a set, the set lights it.
    #
    # But the set's SUN alone leaves the cast reading as two dull shapes against a lit world: the
    # grove is lit for the grove. Every set file carries a `lighting.fighter` rig - key, fill and
    # rim, as offsets from whoever is standing there - written for exactly this. It was only ever
    # applied by the set builder's own --with-character preview, so a film never got it. Each actor
    # now carries that rig, parented to its root, so it travels with the performer through the shot.
    print('[film] set supplied the world and sun; adding its fighter key/fill/rim per actor')
    sj = os.path.join(REPO, 'library', 'sets', os.path.splitext(os.path.basename(arg('set')))[0] + '.json')
    fighter = {}
    if os.path.exists(sj):
        fighter = (json.load(open(sj)).get('lighting') or {}).get('fighter') or {}
    for aid, rig in rigs.items():
        for role, spec in fighter.items():
            L = bpy.data.lights.new(f'{role}_{aid}', 'AREA')
            L.energy = spec.get('energy', 20)
            L.size = spec.get('size', 1.5)
            L.color = tuple(spec.get('color', (1, 1, 1)))[:3]
            o = bpy.data.objects.new(f'L_{role}_{aid}', L)
            o.visible_camera = False                 # a lamp in shot is a white rectangle
            off = Vector(spec.get('offset', (0, 2, 2)))
            o.location = off
            # aim at the actor's chest, about 1.2 m up from the root the offset is measured from
            o.rotation_euler = (Vector((0, 0, 1.2)) - off).to_track_quat('-Z', 'Y').to_euler()
            sc.collection.objects.link(o)
            # FOLLOW THE POSITION, KEEP THE WORLD DIRECTION. Parenting to the root would carry the
            # light's rotation too, so a performer who turns away would swing their own key light
            # round behind them and stay lit exactly as before - which reads as no light source at
            # all. The offsets in a set file are written in the SET's frame (the bamboo key sits
            # back and to the left, where the sun is), so they are world offsets from wherever the
            # performer is standing. Copy Location with an offset is that, exactly: it follows
            # through a dash, a turn or a cut, and the key stays where the sun is.
            cl = o.constraints.new('COPY_LOCATION')
            cl.target = rig.J['root']
            cl.use_offset = True
elif arg('light'):
    MB.studio(sc, arg('light'))              # --light neutral | cinematic: the old studios, for inspecting
    if not flag('no-stage'):
        # No set given: the cast used to stand in a black void with nothing under its feet.
        import film_stage
        film_stage.build(sc, TL, f0, f1)
else:
    # THE DEFAULT. Not a studio: a stage. blender/character/look.py - a mist horizon and a dark floor
    # to stand against, one moon. Measured on frame 60 of sword-mocap, the old default was luma
    # 1% 2 / median 3 / 95% 33: two dim figures in a black void (docs/CHARACTER-LOOK-V2.md).
    # look.stage() brings its own floor and horizon, so blender/film_stage.py (the plain floor and
    # backdrop the motion work added for the studio lights) is used on the --light path above.
    import look as _look
    _look.stage(sc)
# Two rim lights on every actor, set or no set, always behind them from the camera.
_DEMONIC = {a['id'] for a in TL['actors'] if a.get('demonic')}
if not flag('no-rims'):
    import look as _look
    for aid, rig in rigs.items():
        _look.rims(sc, rig, aid, cam, demonic=aid in _DEMONIC)
setup_render(sc, engine=arg('engine'), quality=arg('quality', 'check'),
             samples=int(arg('samples')) if arg('samples') else None)

# COMPOSITING. blender/sets/build_set.py has built bloom and a vignette as compositor nodes since
# the sets existed, and no film has ever called it - grep said 0. So the studio audit's standing
# complaint ("no post FX: no bloom on the eyes and the smear, no grade, no grain") was not a missing
# feature, it was an unwired one. Bloom is also what makes the inner lantern read as LIGHT rather
# than as a patch of pale paint, which is the whole style.
# Values come from the set when there is one (library/sets/*.json "lighting"), since a set's author
# chose them for that world; otherwise the Lantern Origami default.
try:
    sys.path.insert(0, os.path.join(HERE, 'sets'))
    from build_set import post as _post
    _bloom, _vig = float(arg('bloom', 0.55)), float(arg('vignette', 0.35))
    if arg('set'):
        _sj = os.path.join(REPO, 'library', 'sets', os.path.splitext(os.path.basename(arg('set')))[0] + '.json')
        if os.path.exists(_sj):
            _lt = (json.load(open(_sj)).get('lighting') or {})
            _bloom, _vig = float(_lt.get('bloom', _bloom)), float(_lt.get('vignette', _vig))
    if flag('old-post'):
        _post(sc, _bloom, _vig)
    else:
        # bloom and vignette as before, plus what post() never had: a black point and a white point
        import look as _look
        _look.grade(sc, _bloom, _vig)
    print(f'[film] post: bloom {_bloom}, vignette {_vig}')
except Exception as e:                      # a film without bloom is worse, not broken
    print(f'[film] post FX unavailable ({e}); rendering without them')
sc.render.resolution_x, sc.render.resolution_y = [int(v) for v in arg('res', '540x960').split('x')]
# Absolute frame numbers. tools/film.sh renders ranges in parallel into ONE folder, so f0001 must
# mean timeline frame 0 in every worker; numbering each range from 1 would have every worker
# overwrite the first frames of every other one and the film would come out as the last range only.
sc.frame_start, sc.frame_end = f0 + 1, f1 + 1
out = arg('out', os.path.join(REPO, 'output', 'modular', FILM))
os.makedirs(out, exist_ok=True)
sc.render.filepath = os.path.join(out, 'f')
sc.render.image_settings.file_format = arg('format', 'PNG').upper()
if arg('lookat'):
    # Diagnostic: ignore the timeline's camera orientation and aim at the cast, to prove the
    # characters are in frame at all before trusting the quaternion conversion.
    look = bpy.data.objects.new('look', None); sc.collection.objects.link(look)
    look.location = (0, 0, 1.0)
    tr = cam.constraints.new('TRACK_TO'); tr.target = look
    tr.track_axis = 'TRACK_NEGATIVE_Z'; tr.up_axis = 'UP_Y'
    cam.animation_data_clear()
    cam.location = (3.5, -5.0, 2.0)
    cd.lens = 40

print(f'[film] {f1 - f0 + 1} frames -> {out}')
bpy.context.scene.frame_set(f0 + 1)
print('[film] camera at', [round(v,2) for v in cam.location])
for aid, rig in rigs.items():
    print('[film]', aid, 'root at', [round(v,2) for v in rig.J['root'].location])
bpy.ops.render.render(animation=True)
