"""Render the local Rust research scene: an orthographic survey plus named perspective views.

Run only as: blender --background --disable-autoexec <scene.blend> --python scripts/render_rust_reference.py -- <out> [spec.json]
spec.json: {"ortho": [{"name", "center": [x, y], "size": metres}], "views": [{"name", "eye": [x,y,z], "target": [x,y,z], "fov"}]}
Scene coordinates are source metres, Z up. Embedded scripts are never loaded.
"""
import bpy
import json
import math
import sys
from pathlib import Path
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
out = Path(args[0]).resolve(); out.mkdir(parents=True, exist_ok=True)
spec = json.loads(Path(args[1]).read_text()) if len(args) > 1 else {"ortho": [{"name": "overhead", "center": [17, 12], "size": 100}]}
scene = bpy.context.scene
images = Path(bpy.data.filepath).parent / 'exported_images' / 'modern_warfare_2'
if images.is_dir():
    bpy.ops.file.find_missing_files(directory=str(images))
scene.render.engine = 'CYCLES'
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.world = bpy.data.worlds.new('Reference daylight')
scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.7, 0.75, 0.85, 1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.8
for obj in scene.objects:
    if obj.type == 'LIGHT':
        obj.hide_render = True
sun_data = bpy.data.lights.new('Reference sun', 'SUN'); sun_data.energy = 3
sun = bpy.data.objects.new('Reference sun', sun_data); scene.collection.objects.link(sun)
sun.rotation_euler = (0.45, -0.25, 0.6)
cam_data = bpy.data.cameras.new('Survey'); cam = bpy.data.objects.new('Survey', cam_data)
scene.collection.objects.link(cam); scene.camera = cam
manifest = []
for view in spec.get("ortho", []):
    size = view["size"]; cx, cy = view["center"]
    scene.render.resolution_x = scene.render.resolution_y = view.get("pixels", 1600)
    cam_data.type = 'ORTHO'; cam_data.ortho_scale = size
    cam.location = (cx, cy, 300); cam.rotation_euler = (0, 0, 0)  # looking down -Z, image up = +Y
    scene.render.filepath = str(out / (view["name"] + ".png"))
    bpy.ops.render.render(write_still=True)
    manifest.append({**view, "file": view["name"] + ".png"})
    print('REFERENCE_VIEW', view["name"], flush=True)
# Camera looks along -Z by default; X rotation by 90 degrees makes it look along +Y, then Z rotation turns it.
AXES = {'+x': ((1, 0, 0), (math.pi / 2, 0, -math.pi / 2)), '-x': ((-1, 0, 0), (math.pi / 2, 0, math.pi / 2)),
        '+y': ((0, 1, 0), (math.pi / 2, 0, 0)), '-y': ((0, -1, 0), (math.pi / 2, 0, math.pi))}
for view in spec.get("sections", []):
    # Orthographic elevation looking along `axis`, clipped to a slab so foreground objects do not occlude.
    direction, rotation = AXES[view["axis"]]
    cx, cy, cz = view["center"]; near, far = view["depth"]
    scene.render.resolution_x = scene.render.resolution_y = view.get("pixels", 1600)
    cam_data.type = 'ORTHO'; cam_data.ortho_scale = view["size"]
    cam.location = (cx - direction[0] * 200, cy - direction[1] * 200, cz)
    cam.rotation_euler = rotation
    cam_data.clip_start = 200 + near; cam_data.clip_end = 200 + far
    scene.render.filepath = str(out / (view["name"] + ".png"))
    bpy.ops.render.render(write_still=True)
    manifest.append({**view, "file": view["name"] + ".png"})
    print('REFERENCE_VIEW', view["name"], flush=True)
cam_data.clip_start, cam_data.clip_end = 0.05, 1000
for view in spec.get("views", []):
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    cam_data.type = 'PERSP'; cam_data.sensor_fit = 'VERTICAL'; cam_data.sensor_height = 24
    cam_data.lens = 12 / math.tan(math.radians(view.get("fov", 70)) / 2)
    cam.location = view["eye"]
    cam.rotation_euler = (Vector(view["target"]) - Vector(view["eye"])).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(out / (view["name"] + ".png"))
    bpy.ops.render.render(write_still=True)
    manifest.append({**view, "file": view["name"] + ".png"})
    print('REFERENCE_VIEW', view["name"], flush=True)
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2))
