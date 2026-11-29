"""Contact sheet of the pine sway: blender -b <set.blend> -P tools/wind_sheet.py -- --frames 1,13,... [--out sheet.png]
Renders the listed frames from a camera aimed at the pines (small, Cycles 16 spp) and pastes them into one sheet;
prints each pine's top displacement per frame (metres) so the motion is a number as well as a picture."""
import bpy, sys, os, math
from mathutils import Vector
A = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def arg(n, d=None):
    return A[A.index('--' + n) + 1] if '--' + n in A else d
frames = [int(f) for f in arg('frames', '1,13,25,37,49,61,72').split(',')]
out = os.path.abspath(arg('out', 'output/world/wind-sheet.png'))
sc = bpy.context.scene
cam = bpy.data.objects.new('WS_cam', bpy.data.cameras.new('WS_cam'))
sc.collection.objects.link(cam)
cx, cy, cz = [float(v) for v in arg('pos', '2,-4,2.2').split(',')]
tx, ty, tz = [float(v) for v in arg('look', '2,14,7').split(',')]
cam.location = (cx, cy, cz)
cam.rotation_euler = (Vector((tx, ty, tz)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = float(arg('lens', '32'))
sc.camera = cam
sc.render.resolution_x, sc.render.resolution_y = 480, 640
sc.render.resolution_percentage = 100
sc.cycles.samples = 16
sc.render.use_compositing = False
pines = [o for o in sc.objects if o.type == 'EMPTY' and o.get('kit') == 'pine']
tops = {}
for p in pines:
    nd = [c for c in p.children if c.name.endswith('_needles')][0]
    tops[p.name] = (nd, Vector((0, 0, nd.dimensions.z * 0.9)))
rows = []
imgs = []
for f in frames:
    sc.frame_set(f)
    bpy.context.view_layer.update()
    disp = []
    for n, (nd, lp) in tops.items():
        wp = nd.matrix_world @ lp
        rp = nd.parent.matrix_world @ lp
        disp.append((wp - rp).length)
    rows.append((f, max(disp), sum(disp) / len(disp)))
    sc.render.filepath = os.path.splitext(out)[0] + f'-f{f:03d}.png'
    bpy.ops.render.render(write_still=True)
    imgs.append(sc.render.filepath)
for f, mx, mean in rows:
    print(f'WIND frame {f:3d}  pine top moved: max {mx:.2f} m  mean {mean:.2f} m')
try:                                    # the sheet itself needs PIL (system python has it; Blender's may not)
    from PIL import Image
    cols = 4
    sheet = Image.new('RGB', (480 * cols, 640 * ((len(imgs) + cols - 1) // cols)))
    for i, im in enumerate(imgs):
        sheet.paste(Image.open(im).convert('RGB'), (480 * (i % cols), 640 * (i // cols)))
    sheet.save(out)
    print('SHEET', out)
except ImportError:
    print('FRAMES', imgs, '(no PIL in this Blender: paste them with any image tool)')
