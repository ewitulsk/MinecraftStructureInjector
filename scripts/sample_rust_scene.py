"""Sample the local Rust reference onto a 0.25 m surface grid for vanilla reconstruction.

Run only as: blender --background --disable-autoexec <scene.blend> --python scripts/sample_rust_scene.py -- <out-dir>
Writes quarter-metre occupied cells (source metres, Z up) with material ids and the range of surface normals'
Z component, so floors (up-facing), ceilings and walls can be told apart. Raw reference assets stay local.
"""
import bpy
import json
import sys
import time
from pathlib import Path
import numpy as np

out = Path(sys.argv[sys.argv.index('--') + 1]).resolve(); out.mkdir(parents=True, exist_ok=True)
RES = 0.25
LO = np.array([-20.0, -14.0, -10.0]); HI = np.array([52.0, 56.0, 38.0])
DIMS = np.ceil((HI - LO) / RES).astype(np.int64)
SKIP = ('skybox', 'sky_', 'clip', 'portal', 'trigger', 'shadow', 'occlusion', 'caulk', 'nodraw')
images = Path(bpy.data.filepath).parent / 'exported_images' / 'modern_warfare_2'
if images.is_dir():
    bpy.ops.file.find_missing_files(directory=str(images))
materials, material_ids = [], {}


def material_id(mat):
    name = mat.name if mat else 'unknown'
    if name in material_ids:
        return material_ids[name]
    color, image = [0.6, 0.6, 0.6], None
    if mat and mat.use_nodes:
        for node in mat.node_tree.nodes:
            if node.type == 'BSDF_PRINCIPLED':
                socket = node.inputs.get('Base Color')
                if socket and socket.is_linked and socket.links[0].from_node.type == 'TEX_IMAGE':
                    image = socket.links[0].from_node.image
                if socket:
                    color = list(socket.default_value[:3])
    if image and image.size[0] and image.size[1]:
        try:
            pixels = np.empty(len(image.pixels), dtype=np.float32); image.pixels.foreach_get(pixels)
            pixels = pixels.reshape(-1, 4)[::max(1, len(pixels) // 4 // 4096)]
            useful = pixels[pixels[:, 3] > .2]
            if len(useful):
                color = np.median(useful[:, :3], axis=0).tolist()
        except Exception:
            pass
    material_ids[name] = len(materials)
    materials.append({'name': name, 'color': color, 'image': image.filepath if image else None, 'objects': set()})
    return material_ids[name]


codes, mats, normals = [], [], []
started = time.time()
depsgraph = bpy.context.evaluated_depsgraph_get()
for number, inst in enumerate(depsgraph.object_instances):
    obj = inst.object
    if obj.type != 'MESH' or obj.name.endswith('_dec') or '_dec.' in obj.name:
        continue
    m = np.array(inst.matrix_world)
    corners = np.array(obj.bound_box) @ m[:3, :3].T + m[:3, 3]
    if np.any(corners.max(0) < LO) or np.any(corners.min(0) > HI):
        continue
    mesh = obj.data
    verts = np.empty(len(mesh.vertices) * 3, dtype=np.float64); mesh.vertices.foreach_get('co', verts)
    verts = verts.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    mesh.calc_loop_triangles()
    tris = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64); mesh.loop_triangles.foreach_get('vertices', tris)
    tris = tris.reshape(-1, 3)
    mids = np.empty(len(mesh.loop_triangles), dtype=np.int64); mesh.loop_triangles.foreach_get('material_index', mids)
    mapping = np.array([material_id(mt) for mt in mesh.materials] or [material_id(None)])
    tri_mat = mapping[np.clip(mids, 0, len(mapping) - 1)]
    keep = np.array([not any(k in materials[i]['name'].lower() for k in SKIP) for i in tri_mat], dtype=bool) if len(tri_mat) else np.zeros(0, bool)
    a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
    keep &= np.all(hi >= LO, axis=1) & np.all(lo <= HI, axis=1)
    if not keep.any():
        continue
    a, b, c, tri_mat = a[keep], b[keep], c[keep], tri_mat[keep]
    for i in set(tri_mat.tolist()):
        materials[i]['objects'].add(obj.name.split('.')[0])
    ab, ac = b - a, c - a
    n = np.cross(ab, ac); area = np.linalg.norm(n, axis=1); good = area > 1e-10
    a, ab, ac, tri_mat, n, area = a[good], ab[good], ac[good], tri_mat[good], n[good], area[good]
    nz = n[:, 2] / area
    edge = np.maximum(np.maximum(np.linalg.norm(ab, axis=1), np.linalg.norm(ac, axis=1)), np.linalg.norm(ac - ab, axis=1))
    steps = np.clip(np.ceil(edge / (RES * 0.45)), 1, 400).astype(np.int64)
    for s in np.unique(steps):
        sel = steps == s
        u, v = np.meshgrid(np.arange(s + 1), np.arange(s + 1), indexing='ij')
        mask = (u + v) <= s
        uv = np.stack([u[mask], v[mask]], 1) / s  # barycentric pattern shared by these triangles
        pts = a[sel, None, :] + uv[None, :, 0:1] * ab[sel, None, :] + uv[None, :, 1:2] * ac[sel, None, :]
        idx = np.floor((pts - LO) / RES).astype(np.int64)
        inside = np.all((idx >= 0) & (idx < DIMS), axis=2)
        code = (idx[..., 0] * DIMS[1] + idx[..., 1]) * DIMS[2] + idx[..., 2]
        codes.append(code[inside]); mats.append(np.broadcast_to(tri_mat[sel, None], inside.shape)[inside])
        normals.append(np.broadcast_to(nz[sel, None], inside.shape)[inside].astype(np.float32))
    if number % 400 == 0:
        print('SAMPLED', number, round(time.time() - started), flush=True)

codes = np.concatenate(codes); mats = np.concatenate(mats); normals = np.concatenate(normals)
order = np.argsort(codes, kind='stable'); codes, mats, normals = codes[order], mats[order], normals[order]
unique, first = np.unique(codes, return_index=True)
nz_max = np.maximum.reduceat(normals, first); nz_min = np.minimum.reduceat(normals, first)
material = mats[first]
ix = unique // (DIMS[1] * DIMS[2]); iy = (unique // DIMS[2]) % DIMS[1]; iz = unique % DIMS[2]
np.savez_compressed(out / 'quarter-surfaces.npz', index=np.stack([ix, iy, iz], 1).astype(np.int16),
                    material=material.astype(np.int16), nz_max=nz_max.astype(np.float16), nz_min=nz_min.astype(np.float16))
for mt in materials:
    mt['objects'] = sorted(mt['objects'])[:12]
(out / 'materials.json').write_text(json.dumps(materials, indent=1))
(out / 'sampling.json').write_text(json.dumps({'resolution': RES, 'lo': LO.tolist(), 'dims': DIMS.tolist(),
                                               'cells': int(len(unique)), 'seconds': time.time() - started,
                                               'axes': 'source metres, Z up; index = floor((p - lo) / resolution)'}, indent=2))
print('RUST_SAMPLED', len(unique), round(time.time() - started), flush=True)
