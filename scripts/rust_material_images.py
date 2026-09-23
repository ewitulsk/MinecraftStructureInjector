"""Dump each Rust reference material's image textures. Run with blender --background --disable-autoexec."""
import bpy, json, sys
out = sys.argv[sys.argv.index('--') + 1]
result = {}
def walk(tree, found):
    for node in tree.nodes:
        if node.type == 'TEX_IMAGE' and node.image:
            found.append(bpy.path.basename(node.image.filepath) or node.image.name)
        elif node.type == 'GROUP' and node.node_tree:
            walk(node.node_tree, found)
for mat in bpy.data.materials:
    found = []
    if mat.use_nodes and mat.node_tree:
        walk(mat.node_tree, found)
    result[mat.name] = found
json.dump(result, open(out, 'w'), indent=1)
