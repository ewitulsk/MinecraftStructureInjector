# Rust (MW2, 2009) in Minecraft 1.21.1

This is a vanilla-block recreation of *Rust* from *Call of Duty: Modern Warfare 2* (2009), the desert oil yard with the central tower, built at one block per metre. The priorities were **playability**: every area the game lets you reach is reachable, and **the tower above all**. The second was a **clear, sealed boundary**. The structure is 62 × 34 × 60 blocks with 26,554 block records, and it uses vanilla blocks only.

- Download the [structure template `rust.nbt`](../gallery/rust/download/rust.nbt) or the [datapack](../gallery/rust/download/rust-datapack.zip). Placement instructions are in the [gallery notes](../gallery/rust/README.md#download).
- [Gallery: 85 in-game angles](../gallery/rust/index.html), plus [build and verification notes](../gallery/rust/README.md)
- The generator is [`examples/rust.py`](../examples/rust.py), and verification is in [`scripts/verify_rust.py`](../scripts/verify_rust.py).
- Reference tooling: [`scripts/sample_rust_scene.py`](../scripts/sample_rust_scene.py), [`scripts/render_rust_reference.py`](../scripts/render_rust_reference.py), [`scripts/inspect_rust_scene.py`](../scripts/inspect_rust_scene.py) and [`scripts/rust_material_images.py`](../scripts/rust_material_images.py)

## Source and scale

- **Geometry:** [Open3DLab, "Rust (COD: MW2)" by Acoolrocket](https://open3dlab.com/project/d8756ca2-f51c-4bae-aa67-0e13296b2679/), `Rust_MW2.zip`, SHA-256 `c301a0fbc3d97009e9a0101fdd8197125fc22acbd2bf4e8eb20cbba421f133ec`, which matches the published checksum.
  - It was ripped from the game with C2M, and it is fan art licensed CC BY-NC-ND 4.0.
  - It is kept locally under the ignored `artifacts/rust/references/`. Only measurements taken from it drive the generator; no raw asset, texture or reference render is committed or bundled.
- **Layout and access:** checked against the game's map guides.
  - [Call of Duty Wiki, Rust](https://callofduty.fandom.com/wiki/Rust) describes the central tower, the "ladder and two connecting pipes" to the top, the elevated corner reached by the round pipeline, and the tunnels.
  - The remake guides ([vhpg.com, MW3 Rust](http://www.vhpg.com/mw3-rust-map/) and the [Activision tactical map intel](https://blog.activision.com/call-of-duty/2020-02/Modern-Warfare-Tactical-Map-Intel-Rust)) describe reaching the top by "climbing up the center ladder or walking up the exhaust chute", the middle platform by the pipe, and "jump onto" the fuel tank platform.
- **Scale:** the scene is metric at scale 1.0 (game units converted). One block is one metre, and a Minecraft player (1.8 m) matches the game's standing height (≈1.78 m).
  - The fenced yard measures about 55 × 53 m. The main deck is 6.5 m up, the chute landing 10.5 m, the white box roof 10.75 m, the top platform 13 m and the derrick crown 26 m.
  - Coordinates convert as Minecraft `x = source x + 16`, `z = 50 − source y` (north is −z) and feet `y = source z + 9`. The yard floor sits at feet y = 3.

## How it is built

1. **Measure.** Blender samples every triangle of the scene, with embedded scripts disabled, onto a 0.25 m grid. For each cell it records the material and the range of surface normals, so floors, ceilings and walls can be told apart. Material colours come from the diffuse textures.
2. **Classify each metre block.** For each 1 m block, the classifier projects the 64 quarter cells onto the three axis planes:
   - A block that fills a vertical projection is a **wall**, and becomes a full block.
   - One that fills the horizontal projection is a **floor**, and becomes a slab or full block at its surface height rounded to half a block. That keeps decks, ramps and roofs at their true heights.
   - Anything sparser is a **thin member** (a post, beam, rail or lattice), and becomes a fence or iron bars, so open frames stay open.
   - Specks are dropped.
3. **Open ground.** Wherever the game leaves 0.35–1.8 m clear at a column's centre, the two player-height blocks are cleared. Door frames, beams and edge geometry would otherwise round into blocking cells. Complete wall plates are kept, since a wall on a metre grid line sits at a column's edge.
4. **Authored set pieces**, from measured dimensions, where voxels cannot express the shape or the route:
   - **Pipelines:** round pipes follow measured centrelines and radii. The 3 m northern pipeline bends south and sinks into the sand, and there's a broken section outside the east fence. The 2.2 m connecting pipe rises into the east deck. Each column gets the true circle's top and bottom, so the pipes read as round and their tops are walkable.
   - **Storage tanks:** four tanks, 1.85 m radius and 7 m tall, with 1 m gaps between them.
   - **Derrick:** a tapered lattice (four legs, girts and X-bracing) with its drill string and crown block.
   - **Upper lattice:** the open steel frame and chimney above the white box.
   - **Exhaust chute:** a two-block duct on legs. Its top is a run of half steps and stairs that follows the measured profile, 0.75 m at the bottom to 10.5 m at the landing.
   - **Centre ladder:** a 13-block ladder shaft from the ground-floor maze, past the middle platform, to the top platform, with a walkway from the chute landing.
   - **Other:** the sand-covered top platform, the burnt tanker (orange tank, black chassis, white cab) and the pickup.
5. **Boundary.** A 3 m chain-link fence (iron bars and posts) follows the measured fence line, and the pipeline closes the north-west. **Barrier blocks rise above the fence to the build ceiling**, like the game's invisible clip walls. The line stays visible, and no rooftop, prop, pipe or tower jump can clear it. Barriers inside the derrick and the upper lattice keep that scenery unclimbable, as in the game.
6. **Cleanup.** Small floating clusters are removed (`Structure.remove_floating`). Iron bars and fences get explicit connections, since placement suppresses neighbour updates.

## Verification

Everything below ran in a hidden 1.21.1 client through the Structure Lab tools.

- **Boundary.** `analyze_reachability` flood-fills every standing position reachable from the south spawn. It uses the live world's collision shapes, walks with a 0.6 step, jumps up to 1.25 blocks, falls, and climbs ladders. It found **2,637 reachable positions and 0 escapes** past the fence line, and **0 escapes with jumping disabled**.
- **Access.** All ten areas the game makes accessible are reachable, and **each route was walked end to end by a native server player** (`verify_route`):

  | Area | Native walk |
  | --- | --- |
  | Tower top (13 m) via the centre ladder | 45/45 points, 14 ladder-climb ticks |
  | Ladder base (ground-floor maze) | 38/38 |
  | Chute landing (10.5 m) via the exhaust chute | 36/36 |
  | Middle platform, west / east | 42/42 · 49/49 |
  | Fuel tank platform | 35/35 |
  | Pipeline, west / east | 91/91 · 73/73 |
  | Connecting pipe | 57/57 |
  | Derrick floor (the elevated corner) | 91/91 |

  With jumping disabled, every area is still reachable except the fuel tank platform. The game's guide also has you jump onto it from the middle platform.
- **Ground-level fidelity.** A flood fill on the game geometry reaches 1,715 of the fenced yard's source-metre columns at ground level, standing upright with walls between column centres blocking. That fill was compared with Minecraft's reachability:
  - **Lost:** 86 columns, mostly one-block slivers and the edge of the dunes by the north fence.
  - **Added:** 301 columns, where small props (sandbags, cases, debris) are simplified away or crawl spaces are passable upright at block scale. Enclosed spaces that the game seals, such as the west container and the north-east office, stay sealed.
- **Views.** 85 angles (20 standing stations × 4 directions, plus aerials and an overhead) captured in 191 s, all at 1920×1080. Every station is a verified standing position.
- **Export.** `export_structure` produced a clean NBT (DataVersion 3955) and a datapack (pack format 48) with **no non-vanilla dependencies**. Place it with `/place template mw2:rust ~ ~ ~`.

These checks cover collision, stepping, jumping and ladder climbing. They are not keyboard-input, combat, spawn or multiplayer tests. The build supplies the map, not a game mode.

## Reproducing

Needs Blender 5 and the reference archive (ask before downloading it; see the licence above).

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe'
$scene = 'artifacts/rust/references/scene/Rust (MW2 2009).blend'
& $blender --background --disable-autoexec $scene --python scripts/sample_rust_scene.py -- artifacts/rust/reference-grid
.\.venv\Scripts\python.exe examples/rust.py --output artifacts/rust/final/rust.nbt
.\.venv\Scripts\python.exe scripts/launch_hidden.py --scenario lab --directory artifacts/rust-lab
$env:STRUCTURELAB_CONNECTION = (Resolve-Path artifacts/rust-lab/structurelab/connection.json).Path
.\.venv\Scripts\python.exe scripts/verify_rust.py artifacts/rust/final/rust.nbt artifacts/rust/final
.\.venv\Scripts\python.exe scripts/capture_build.py artifacts/rust/final --name rust --namespace mw2
.\.venv\Scripts\python.exe scripts/rust_gallery.py
```

`scripts/render_rust_reference.py` renders reference views, clipped orthographic sections and top-down surveys of the scene. Matching Minecraft camera poses (source eye `(x, y, z)` → `(x + 16, z + 9, 50 − y)`) give side-by-side comparisons during review.

## Limitations

- The build uses one block per metre. Thin steel members become fences, round shapes are quantized, and the chute's smooth slope becomes half steps and stairs.
- The colours are approximations from vanilla blocks.
- Minecraft cannot crawl through 1.5 m gaps the way the game's prone stance can. Such crawl spaces were left passable upright rather than sealed.
- The desert beyond the fence is a flat three-block sand apron, not the game's dunes.
- The yard is flat superflat-style sand in the lab. The exported template includes its own sandstone base.
