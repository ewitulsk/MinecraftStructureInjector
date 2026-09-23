# Working notes

Hard-won operational details for this repo (Minecraft Structure Lab, MC 1.21.1 / NeoForge 21.1.250).

## Pipeline

- Generator entry points take `--output` = the **`.nbt` file path**, not a directory
  (e.g. `python examples/salt_creek_townhomes.py --output artifacts/salt_creek/2730_n_1st.nbt`).
- Live lab: `STRUCTURELAB_CONNECTION` env var → `artifacts/<lab>/structurelab/connection.json`.
  Boot a hidden client with `scripts/launch_hidden.py`; Java 21 required.
- `submit_structure(nbt, views_json)` returns a revision UUID and processes async
  (`validating` → `capturing` → `complete`). Poll `lab_status()`; routes/captures need `complete`.
- `export_structure(revision_uuid, output_path, namespace=..., name=...)` — takes the
  **revision UUID**, not a file path, and only works on `complete` revisions. Writes a clean
  `.nbt` + datapack `.zip`; `dependencies` must be `[]`.
- `artifacts/` is ignore-listed for the agent's file tools: write files there via shell/Python,
  and copy PNG captures to a temp dir to view them.

## Native walking tests (`scripts/walk_routes.py`)

Reads `<folder>/route-repairs.json` (`[{from, to, points:[[x,y,z]...]}]`), offsets each point by
+0.5 in x/z, runs forward + reverse, writes `native-walking.json`.

The mover (`LabSession.walkRoute`) is a real server player AABB, no jumping:

- Consecutive points must be **≤ 4 m apart in 3D** (400 error otherwise).
- A point counts reached when horizontal distance < 0.04 **and** |dy| < 0.65 —
  put waypoint y near the real surface (carpet ≈ +0.06 over slab; stair tread mid ≈ +0.75).
- Step height ≈ 0.6: closed doors block (place `open:true`), full-block curbs block
  (use bottom slabs), and any block left floating above a stair tread blocks the climb.

## Building-circulation traps (all hit on salt_creek)

Construction order that works: **walls → floors/carpet → basement carve → stairs → doors → fixtures**.

- Carve stairwells **per-step**: clear from `step_y + 1` to the ceiling, not a fixed band —
  walls crossing a stair run leave remnant blocks above low treads that scalp the climber.
- Place carpet **on** the slab (y = slab+1), not replacing the slab — otherwise the top stair's
  high edge sits ~1 m above the landing surface and descending routes fail at the first step.
- Place carpet before partition walls, or it overwrites wall bottom rows (thin see-through seam).
- Basement room carving deletes stair blocks — carve rooms first, then place stairs.
- Auto guard rails fill cells beside floor openings; a doorway in the same column gets
  **sandwiched between two rails** and becomes unreachable — keep doors ≥2 cells from stair
  runs, or carve them after rails.
- `win()` jamb trim can overwrite a door's upper half — place facade doors after windows on
  shared wall planes.
- Edge-of-footprint cells are all "walls" — a 3-wide bay has a 1-wide interior; doors in the
  corner columns open into side walls.
- Structure-block / datapack path for 1.21.1 is the **singular** `data/<ns>/structure/<name>.nbt`.
  Players must drop the zip in `<instance>/saves/<world>/datapacks/` — the profile-level
  `datapacks/` folder is ignored by the game; then `/reload`.
