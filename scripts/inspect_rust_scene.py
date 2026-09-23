"""List the Rust reference scene's objects, units and bounds.

Run only as: blender --background --disable-autoexec <scene.blend> --python scripts/inspect_rust_scene.py -- <out.json>
"""
import bpy
import json
import sys
from collections import Counter
from pathlib import Path
from mathutils import Vector

out = Path(sys.argv[sys.argv.index('--') + 1])
scene = bpy.context.scene
depsgraph = bpy.context.evaluated_depsgraph_get()
kinds = Counter(o.type for o in bpy.data.objects)
lo, hi = [1e18] * 3, [-1e18] * 3
objects = []
for inst in depsgraph.object_instances:
    obj = inst.object
    if obj.type != 'MESH':
        continue
    corners = [inst.matrix_world @ Vector(c) for c in obj.bound_box]
    olo = [min(c[i] for c in corners) for i in range(3)]
    ohi = [max(c[i] for c in corners) for i in range(3)]
    for i in range(3):
        lo[i] = min(lo[i], olo[i]); hi[i] = max(hi[i], ohi[i])
    objects.append({'name': obj.name, 'instance': inst.is_instance, 'faces': len(obj.data.polygons),
                    'min': [round(v, 2) for v in olo], 'max': [round(v, 2) for v in ohi],
                    'materials': [m.name for m in obj.data.materials if m][:6]})
objects.sort(key=lambda o: -o['faces'])
json.dump({'unit_system': scene.unit_settings.system, 'scale_length': scene.unit_settings.scale_length,
           'kinds': kinds, 'mesh_instances': len(objects), 'bounds': [lo, hi],
           'collections': [c.name for c in bpy.data.collections][:80], 'objects': objects}, out.open('w'), indent=1)
print('WROTE', out, len(objects))
