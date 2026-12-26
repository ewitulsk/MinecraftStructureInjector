# Create, Aeronautics and Sable builds

Structure Lab can author Create schematics, including physics vehicles for Create Aeronautics / Sable, against
whatever mod set a launcher profile contains, and prove them in a real game: placement, physics, driving and every
survival interaction. The worked example is the [Grand Marquis](GRAND_MARQUIS.md);
the [intro truck](INTRO_TRUCK.md) is driven by a computer and a wireless controller.

## 1. A lab with the mods

```powershell
# All enabled jars of the profile (default: Modrinth "1.21.1 Testbed"), plus any compat mods under test
.\.venv\Scripts\python.exe scripts/launch_hidden.py --scenario lab --mods modded --directory artifacts/lab-modded `
    --extra-mods D:\MinecraftMods\CreateCompatMods\tl-schematic-compat\build\libs
# Vanilla-only creative builds
.\.venv\Scripts\python.exe scripts/launch_hidden.py --scenario lab --mods unmodded --directory artifacts/my-lab
```

`--mods modded` copies the profile's enabled jars into the lab's `mods/` folder and seeds the profile's configs once
(mod welcome-screen flags, gameplay settings). A lab directory keeps its mode for life (a modded world must not open
without its mods). Startup takes about a minute; welcome screens that mods open instead of the title screen are
closed automatically. The world still starts frozen; see *Simulation* below.

## 2. Know what can be built: the catalog

`build_catalog` dumps the live registries to `structurelab/catalog/catalog-<mod-set hash>.json`: every mod (version,
file, required dependencies), every block (name, properties and defaults, item, tags, tooltip text, block entity
type and class), items, entity types, and data-driven rules such as Sable's `physics_block_properties` (mass,
friction, volume). Each block entity is classified by how a Create schematic print treats it:

| policy | meaning |
| --- | --- |
| `full` | in `create:safe_nbt`: all NBT survives |
| `writer` | a registered `SafeNbtWriterRegistry` writer decides |
| `partial` | a Create smart block entity: scroll values, filters, frequencies survive, custom keys do not |
| `dropped` | nothing survives |

`catalog_search` queries the newest catalog (id, name, tooltip, tags). The hash changes when the mod set changes, so
a new catalog is built whenever mods are added or updated. `block_shapes` returns the exact outline boxes of every
state of given blocks.

## 3. Author: the Create kit and the copycat compiler

[`structurelab.create`](../python/structurelab/create.py) writes block-entity NBT exactly as the mods read it:
copycats (single-material and multistate: slab, byte, half layers, board, byte panel), redstone links and
frequencies, the linked typewriter's key bindings, wheel mounts with tires and suspension, portable engines, the
Physics Assembler, seats, and Super Glue entities (template entities are supported end to end now).

[`structurelab.sculpt`](../python/structurelab/sculpt.py) compiles a sculpted model into Copycats+ blocks. Model the
build as a material field at 1/8 block (numpy array, 0 = air); for each cell the compiler picks the copycat shape and
material(s) with the smallest voxel error from the live shape library, uses double slabs and bytes for two-tone
cells, and plain blocks for full cells. Material weights keep an interior lining from ever showing outside. Rules:
every surface must lie on a cell face (a 2/8 plate floating mid-cell has no copycat), and thin slanted glass is best
modelled as a solid wedge (copycat slopes represent it exactly).

[`structurelab.physics`](../python/structurelab/physics.py) computes mass and centre of mass from the catalog's Sable
data (within 1% of Sable's own `/sable info` mass, and the same centre of mass); `balance_z` adds ballast.

## 4. Simulation, physics bodies and a survival player

| Tool / RPC | What it does |
| --- | --- |
| `sim_tick` | freeze, unfreeze or step the game (placement stays frozen; physics needs it running) |
| `run_command` | allowlisted commands: `sable`, `aerotoolgun`, `simulated`, vanilla world tools |
| `list_sublevels` | Sable bodies: pose, heading, tilt, plot bounds (blocks live in a far-away plot) |
| `inspect_blocks` / `inspect_block_entities` | with `absolute=true`, read blocks inside a moving body |
| `list_entities` | entities (glue, seats, items) with optional NBT |
| `player_setup` | the hidden client's player: survival mode, position, held item |
| `player_use`, `aim` RPC | right-click through the real client; `aim` turns the player, lets the game's crosshair pick decide what is visible (Sable-aware) and clicks only on target |
| `player_keys` | press / release keys through Minecraft's keyboard handler (the typewriter reads these) |
| `check_reach` | reach and line of sight from the player's eye to a block in the world |

[`structurelab.vehicle`](../python/structurelab/vehicle.py) wraps these into a harness: `assemble` (place and
`/sable assemble area`), `print_toolgun`, `Body.plot/world/blocks/block_entities/aim_use/integrity`, `hold` and
`summary` for driving. Old bodies saved in the lab world reload a few seconds after it opens; `clear_bodies` waits
them out. [`scripts/verify_grand_marquis.py`](../scripts/verify_grand_marquis.py) is a complete survival playthrough.

## 5. Deliver and state the requirements

- **Create schematic** (`.nbt`): the structure file itself, with glue and a Physics Assembler; survival players print
  it with a schematicannon and assemble it.
- **Toolgun blueprint** (`.excraft`, [`structurelab.exports.toolgun_blueprint`](../python/structurelab/exports.py)):
  the Toolgun's native plot format; it prints as a live physics body (`/aerotoolgun print_blueprint`, or the survival
  Portable Structure Printer). The Toolgun rejects plain `.nbt` files and Sable `sub_levels` files whose root is empty.
- **Minimum mod set** (`mod_requirements`, [`structurelab.requirements`](../python/structurelab/requirements.py)):
  every namespaced id in the file (palette, block entities, entities and item ids nested in NBT such as tires,
  frequency items and copycat materials) is resolved to the jar whose assets define it, nested jar-in-jar mods
  are attributed to the jar a player installs, the set is closed over required dependencies, and Modrinth
  project/version ids come from the launcher database. File formats add their own dependency (`.excraft` needs the
  Toolgun). Unresolved ids are listed; a schematic from createmod.com that needs mods you lack shows them there.

## 6. Schematic fidelity and compat mods

`schematic_fidelity` runs Create's own `BlockHelper.prepareBlockEntityData` (the filter used by schematicannons and
creative placement) over every placed block entity and reports, per block, the NBT keys a print would drop (kinetic
network state excluded). Runtime state (fuel, cached values, sub-level links) is expected to drop; lost
*configuration* means the addon needs a compat mod.

Compat mods live in `D:\MinecraftMods\CreateCompatMods`. The pattern is a tiny NeoForge mod that registers one
`SafeNbtWriterRegistry` writer per block entity type, driven by a `schematic_keys.json` list of keys to keep:

1. Place the addon's blocks with non-default settings in a modded lab and save `schematic_fidelity`'s JSON.
2. `python scripts/new_compat_mod.py --mod-id <id> --name "<name>" --addon <addon mod id> --report <json>` copies the
   template, drops runtime keys and writes `schematic_keys.json`. Review it, then `gradlew build`.
3. Relaunch the lab with `--extra-mods <mod>/build/libs` and re-run the fidelity check.

[`tl-schematic-compat`](../../CreateCompatMods/tl-schematic-compat/README.md) is the first one: Transmission &
Linkage lost every hydraulic and universal-joint setting in schematics; with it only derived values drop.

## Traps (all found in the lab)

- A Create scroll value missing from NBT loads as **0**, below many blocks' minimum (a wheel mount then has no
  suspension). Always write `ScrollValue`.
- A Create **gearbox reverses straight-through connections**. Use a shaft, cogwheel or encased chain drive as an axle.
- Offroad wheel mounts steer toward a **powered side face**. Keep redstone sources away from mount sides.
- Create link receivers **weak-power all six neighbours**: they open trapdoors above them, and a receiver touching a
  transmitter on its own frequency latches the signal on forever. A receiver strong-powers the block it is attached to.
- Diodes (latches, repeaters) break without a **full block under them** and take attached links with them.
- Glass holds a link and conducts no redstone: stand a receiver on glass when the block below touches something
  redstone-sensitive.
- Portable engines take fuel on a **side face or off-centre on top** (the top centre is the direction value box).
  Engines sharing a shaft auto-flip to match whichever started first: author their `ScrollValue` so they agree.
- Vehicle top speed goes as **wheel RPM over body mass**; tire size does not matter; Create caps rotation at
  256 RPM; a wheel mount costs 16 SU/RPM; a portable engine gives 2048 SU at 32 RPM.
- Copycats validate their material against the stored `Item`: write both or the block resets to its base.
  Multistate shapes (slab, byte, half layers, board, byte panel) need the `copycats:multistate_copycat` entity.
- Clearing a placed copycat drops its material as an item; placement now discards those items.
- Chain drive `part` and `axis_along_first` are neighbour-derived: lower coordinate = `start`; an x-axis chain along
  z has `axis_along_first=false`, a z-axis chain along x `true`, an x-axis chain along y `true`.
- The Simulated directional gearshift's powered sides are its `facing` (left) and the opposite (right); its shaft runs
  perpendicular to `facing`.
- A key released and pressed again in the same tick can be lost by the typewriter: pause between them.
- At about 2.5:1, lids and hoods sit above standing eye height; give players a step (protruding bumpers).
