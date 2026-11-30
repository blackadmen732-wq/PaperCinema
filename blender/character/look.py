"""LOOK: the light, the stage and the grade a paper character is SHOT under.

    import look
    look.stage(scene)                          # only when there is no set: a mist horizon and a dark floor
    look.rims(scene, rig, 'hero', cam)         # two rim lights per actor, always behind them from the camera
    look.grade(scene, bloom=0.6, vignette=0.4) # bloom, a real black point and white point, vignette

Why this file exists (docs/CHARACTER-LOOK-V2.md has the numbers). A film frame measured luma
1% = 2, median = 3, 95% = 33: two dim figures in a black void, nothing bright anywhere. The look
target (docs/LOOK-TARGET.md) is 1% under 10, median near 50, 95% above 195 - a dark picture WITH
bright accents. Three things were missing, and each is one function here:

  1. Something to stand out FROM. A character in a void has no background value to separate from, so
     no amount of light on the figure makes a picture. stage() gives the default (set-less) path a
     band of cool mist at the horizon and a dark paper floor that fades into it. The figures then
     stand as shapes against light, and the warm inner light has a cool field to be warm against.
  2. A rim. Blender Studio's own NPR short: "there was almost always some kind of rim light on the
     characters to lift them off the backgrounds" (docs/WHY-IT-LOOKS-FLAT.md). rims() hangs two on
     every actor - warm one side, cool the other - on a pivot that follows the actor and turns to
     face away from the camera, so they are a rim in EVERY shot, not only the one they were placed for.
  3. A grade. post() in build_set.py is bloom and a vignette; it never set a black or a white point.

Colour law (AGENTS.md rule 4): amber is human, crimson is demonic. A demonic actor's warm rim is
crimson; nothing else changes.
"""
import bpy
from mathutils import Vector

AMBER = (1.0, 0.60, 0.26)
CRIMSON = (1.0, 0.10, 0.06)
COOL = (0.55, 0.72, 1.0)
MIST = (0.36, 0.44, 0.56)          # the horizon: cool, so the amber inside the paper reads as WARM


def _nt(owner):
    owner.use_nodes = True
    nt = owner.node_tree
    nt.nodes.clear()
    return nt


# --------------------------------------------------------------------------- the stage (no set)
def stage(scene, *, mist=MIST, horizon=2.0, sky=0.010, band=0.42, floor=(0.022, 0.024, 0.030),
          key=2.6, key_color=(0.78, 0.86, 1.0), coll=None):
    """A place to stand when no set was given: a mist band at the horizon, darkness above it, a dark
    paper floor that fades into the mist, and one cool key (a moon) from high front-left.

    horizon   brightness of the mist at eye level       band   how high it reaches (sine of elevation)
    sky       brightness overhead                       key    the moon's strength (a sun lamp, W/m2)
    """
    coll = coll or scene.collection
    w = bpy.data.worlds.new('PC_Stage')
    scene.world = w
    nt = _nt(w)
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'EASE'
    e = ramp.color_ramp.elements
    # z is the sine of the view elevation, remapped 0..1 below. Under the horizon: floor dark. At the
    # horizon: the mist. Above: falls away to night.
    e[0].position, e[0].color = 0.47, (0.02, 0.02, 0.02, 1)
    e[1].position, e[1].color = 0.50, (1, 1, 1, 1)
    # an exponential fall-off in five stops, so the mist has no top edge
    for k, v in ((0.10, 0.52), (0.24, 0.22), (0.45, 0.085), (0.72, 0.030), (1.0, sky / max(horizon, 1e-6))):
        el = e.new(0.5 + band * 0.5 * k)
        el.color = (v, v, v, 1)
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value, mr.inputs['From Max'].default_value = -1.0, 1.0
    nt.links.new(sep.outputs['Z'], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], ramp.inputs['Fac'])
    bg = nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (*mist, 1)
    st = nt.nodes.new('ShaderNodeMath')
    st.operation = 'MULTIPLY'
    st.inputs[1].default_value = horizon
    nt.links.new(ramp.outputs['Color'], st.inputs[0])
    nt.links.new(st.outputs[0], bg.inputs['Strength'])
    out = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(bg.outputs[0], out.inputs['Surface'])

    # the floor: dark washi, fading to the mist colour with distance so it has no edge
    me = bpy.data.meshes.new('PC_StageFloor')
    R = 140.0
    me.from_pydata([(-R, -R, 0), (R, -R, 0), (R, R, 0), (-R, R, 0)], [], [(0, 1, 2, 3)])
    fl = bpy.data.objects.new('PC_StageFloor', me)
    coll.objects.link(fl)
    m = bpy.data.materials.new('PC_StageFloor')
    nt = _nt(m)
    pb = nt.nodes.new('ShaderNodeBsdfPrincipled')
    pb.inputs['Base Color'].default_value = (*floor, 1)
    pb.inputs['Roughness'].default_value = 0.85
    if 'Specular IOR Level' in pb.inputs:
        pb.inputs['Specular IOR Level'].default_value = 0.12     # no mirror of the mist at grazing angles
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (*mist, 1)
    em.inputs['Strength'].default_value = horizon
    cd = nt.nodes.new('ShaderNodeCameraData')
    dr = nt.nodes.new('ShaderNodeMapRange')
    dr.interpolation_type = 'SMOOTHSTEP'
    dr.inputs['From Min'].default_value, dr.inputs['From Max'].default_value = 9.0, 80.0
    nt.links.new(cd.outputs['View Distance'], dr.inputs['Value'])
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(dr.outputs['Result'], mx.inputs['Fac'])
    nt.links.new(pb.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(mx.outputs[0], out.inputs['Surface'])
    me.materials.append(m)

    # the moon: a SUN lamp, so it is a direction and not a place. The cast can cross the whole floor
    # and stay lit the same, and a turning performer does not carry their key round with them.
    L = bpy.data.lights.new('PC_Moon', 'SUN')
    L.energy, L.color, L.angle = key, key_color, 0.14
    o = bpy.data.objects.new('PC_Moon', L)
    o.rotation_euler = (Vector((0, 0, 0)) - Vector((-2.4, -2.9, 3.6))).to_track_quat('-Z', 'Y').to_euler()
    coll.objects.link(o)
    return fl


# --------------------------------------------------------------------------- rims
def rims(scene, rig, name, cam=None, *, demonic=False, warm=90.0, cool=90.0, kick=38.0, coll=None):
    """Two rim lights on one actor: warm (amber, or crimson for a demon) behind one shoulder, cool
    behind the other.

    They hang on a pivot that COPIES THE ACTOR'S POSITION and stays turned AWAY FROM THE CAMERA
    (a locked track about Z). So they follow a dash or a cut, they are behind the figure from
    wherever the shot is looking, and the pivot never takes the performer's own rotation - a rim that
    turns with the body lights the same edge whatever the body does, which reads as no light at all.
    """
    coll = coll or scene.collection
    root = rig.J['root'] if hasattr(rig, 'J') else rig
    piv = bpy.data.objects.new('PC_RimPivot_' + name, None)
    coll.objects.link(piv)
    cl = piv.constraints.new('COPY_LOCATION')
    cl.target = root
    if cam is not None:
        lt = piv.constraints.new('LOCKED_TRACK')
        lt.target = cam
        lt.track_axis = 'TRACK_NEGATIVE_Y'       # the pivot's -Y looks at the camera: +Y is 'behind'
        lt.lock_axis = 'LOCK_Z'
    made = []
    specs = [('warm', (1.55, 2.3, 2.25), warm, 0.9, CRIMSON if demonic else AMBER),
             ('cool', (-1.9, 1.9, 1.55), cool, 1.1, COOL)]
    if kick:
        # a low cool fill from the camera's side, so a figure with its back to the lens (an over-the-
        # shoulder shot) is a dark SHAPE with planes in it and not a black hole in the frame
        specs.append(('kick', (-2.2, -2.6, 0.7), kick, 2.2, COOL))
    for role, off, energy, size, col in specs:
        L = bpy.data.lights.new(f'PC_rim_{role}_{name}', 'AREA')
        L.energy, L.size, L.color = energy, size, col
        o = bpy.data.objects.new(L.name, L)
        o.visible_camera = False                 # a lamp in shot is a white rectangle
        coll.objects.link(o)
        o.parent = piv
        o.location = off
        o.rotation_euler = (Vector((0, 0, 1.25)) - Vector(off)).to_track_quat('-Z', 'Y').to_euler()
        made.append(o)
    return made


# --------------------------------------------------------------------------- grade
def _setp(node, name, value):
    """Blender 4.5 moved many compositor properties to inputs; try both."""
    if name in node.inputs:
        try:
            node.inputs[name].default_value = value
            return
        except Exception:
            pass
    attr = name.lower().replace(' ', '_')
    if hasattr(node, attr):
        try:
            setattr(node, attr, value)
        except Exception:
            pass


def grade(scene, bloom=0.6, vignette=0.4, *, black=0.012, white=0.61, contrast='AgX - Medium High Contrast',
          exposure=0.0, grain=0.0):
    """Bloom, a black point, a white point, a vignette.

    black / white are in DISPLAY space (after the view transform), applied with the scene's own curve
    mapping: whatever is at or under `black` becomes 0, whatever is at or over `white` becomes 1. That
    is the "something at black, something at white" the look target asks for, done where a colourist
    does it and not by pushing lights about.
    """
    vs = scene.view_settings
    try:
        vs.view_transform = 'AgX'
        vs.look = contrast
    except Exception as e:                       # an older or leaner OCIO config
        print('[look] view transform / look not set:', e)
    vs.exposure = exposure
    vs.use_curve_mapping = True
    cm = vs.curve_mapping
    cm.black_level = (black, black, black)
    cm.white_level = (white, white, white)
    cm.update()

    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new('CompositorNodeRLayers')
    comp = nt.nodes.new('CompositorNodeComposite')
    sock = rl.outputs['Image']
    if bloom > 0:
        g = nt.nodes.new('CompositorNodeGlare')
        try:
            g.glare_type = 'BLOOM'
        except Exception:
            try:
                g.glare_type = 'FOG_GLOW'
            except Exception:
                pass
        _setp(g, 'Quality', 'MEDIUM')
        _setp(g, 'Threshold', 1.0)
        _setp(g, 'Strength', bloom)
        _setp(g, 'Size', 0.55 if 'Size' in g.inputs else 8)
        if hasattr(g, 'mix'):
            try:
                g.mix = -1 + bloom
            except Exception:
                pass
        nt.links.new(sock, g.inputs['Image'])
        sock = g.outputs['Image']
    if vignette > 0:
        em = nt.nodes.new('CompositorNodeEllipseMask')
        _setp(em, 'Width', 1.05)
        _setp(em, 'Height', 0.92)
        for k, v in (('width', 1.05), ('height', 0.92)):
            if hasattr(em, k):
                try:
                    setattr(em, k, v)
                except Exception:
                    pass
        bl = nt.nodes.new('CompositorNodeBlur')
        for k in ('size_x', 'size_y'):
            if hasattr(bl, k):
                setattr(bl, k, 170)
        if 'Size' in bl.inputs:
            try:
                bl.inputs['Size'].default_value = (170, 170)
            except Exception:
                try:
                    bl.inputs['Size'].default_value = 1.0
                except Exception:
                    pass
        nt.links.new(em.outputs['Mask'], bl.inputs['Image'])
        mr = nt.nodes.new('CompositorNodeMapRange')
        mr.inputs['To Min'].default_value = 1.0 - vignette
        mr.inputs['To Max'].default_value = 1.0
        nt.links.new(bl.outputs['Image'], mr.inputs['Value'])
        mx = nt.nodes.new('CompositorNodeMixRGB')
        mx.blend_type = 'MULTIPLY'
        nt.links.new(sock, mx.inputs[1])
        nt.links.new(mr.outputs['Value'], mx.inputs[2])
        sock = mx.outputs['Image']
    nt.links.new(sock, comp.inputs['Image'])
    return nt


def light_film(scene, rigs, cam, *, has_set=False, demonic=None, bloom=0.6, vignette=0.4, do_grade=True):
    """Everything a film needs, in one call: the stage (unless a set was loaded), two rims per actor,
    and the grade. `rigs` is {actor id: Rig}; `demonic` is the set of actor ids lit crimson."""
    demonic = set(demonic or ())
    if not has_set:
        stage(scene)
    for aid, rig in rigs.items():
        rims(scene, rig, aid, cam, demonic=aid in demonic)
    if do_grade:
        grade(scene, bloom, vignette)
    return scene
