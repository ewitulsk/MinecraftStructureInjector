# Live camera and live patching

Batch capture (`submit_structure` → `get_capture`) is still the regression tool: fixed views, full resolution, retained per revision. The live camera is the exploration tool. An agent steers one camera in the running client and gets a frame back per call, the way it would drive a 3D viewer.

```
Agent ──MCP──▶ server.py ──HTTP /rpc──▶ LabBridge ──▶ LiveCamera (render thread)
                                                    ├─ server thread: LabSession.move (spectator teleport)
                                                    └─ LabSession.patch / snapshot (server thread)
```

## Placement without capture

`submit_structure(path, views_path, capture=false)` validates, clears and places as usual, then stops in the **`placed`** state without taking screenshots. `placed` counts as done for the live camera, `test_walking_route`, `inspect_blocks`, `recapture_views`, `patch_blocks`, `snapshot_structure` and `export_structure`. The example house reaches `placed` in about 0.6 s. Placement time scales with chunk columns: one column is cleared or placed per server tick.

## Camera calls

| Tool | Request |
| --- | --- |
| `camera_set(pos, yaw, pitch, fov, width, hi_res, render_distance)` | Absolute pose. Omitted fields keep the current value. |
| `camera_move(forward, right, up, yaw_delta, pitch_delta)` | Horizontal move along the current heading, then rotation. Applied in the mod against its stored pose. |
| `camera_look_at(target, pos?)` | Aims at a point from the current or a new eye position. |
| `camera_orbit(target, radius, azimuth, elevation)` | The eye sits on a sphere around the target. `azimuth` is the view yaw, and `elevation` is the pitch. |
| `camera_frame(bbox_min, bbox_max, yaw, pitch, fov)` | Fits an inclusive block box: the box's bounding sphere fills the vertical FOV. |
| `camera_sweep(target, count, radius, elevation)` | `count` orbit frames (2–16), combined into one labelled contact sheet. |
| `camera_pick(points)` | Maps up to 64 `[u, v]` image points (0–1, top-left origin) of the last frame to blocks. |
| `camera_save_view(views_path, view_id, angle_id)` | Adds the current pose to a views sidecar. A new ID adds a pad, and an existing ID at the same position gets the angle. |
| `camera_state()` / `camera_release()` | Reads the pose, or ends the session. |

Conventions:

- `pos` is the **eye** position relative to the structure origin `(0, -60, 0)`. Batch views store the feet `position` plus `eye_height` (1.62), and `camera_save_view` converts between them.
- Yaw 0 faces +Z and yaw −90 faces +X. Positive pitch looks down. Pitch is clamped to ±90 and yaw is wrapped.
- The forward vector is `(-sin yaw·cos pitch, -sin pitch, cos yaw·cos pitch)`. FOV is vertical, 30–110°.
- The camera must stay within 2048 blocks of the origin.

Every frame returns the image as MCP image content (1024 px wide by default, 256–1920 via `width`, or the full framebuffer with `hi_res`) plus metadata. This example is `camera_look_at(target=[18.5, 2.5, 15.5], pos=[26, 6, 8])`, abridged:

```json
{"pose": {"pos": [26, 6, 8], "yaw": 45.0, "pitch": 18.3, "fov": 70, "forward": [-0.67, -0.31, 0.67]},
 "crosshair": {"hit": true, "pos": [18, 2, 15], "block": "minecraft:gold_block", "state": "Block{minecraft:gold_block}", "face": "east", "distance": 10.4},
 "frames_waited": 18, "elapsed_ms": 594, "far": true, "sequence": 1,
 "file": ".../structurelab/live/frame-1.png", "width": 1024, "height": 576, "framebuffer": [1920, 1080]}
```

The crosshair and `camera_pick` report what the image shows: they skip blocks that do not render, such as barrier walls and structure voids, and count them in `invisible_skipped`.

Frames are written to a 64-slot ring in `<instance>/structurelab/live/`. Copy any frame you want to keep.

## Readiness and latency

A frame is taken after the server-side teleport completes and all of these hold: the camera is within 0.2 blocks and 0.5° of the pose, no screen is open, the section render queue is empty, there's no pending light work, and the 5×5 chunks around the camera are loaded. The mod requires 3 consecutive ready frames. A "far" frame requires 8 frames and at least 250 ms. A frame is far when it's the first of a session, the move exceeds 48 blocks, the render distance changed, or the world changed since the last frame (a patch or placement). The default timeout is 20 s (1–60 via `timeout`).

Measured on the example house (hidden client, 30 fps cap, `scripts/verify_camera.py`):

| Move | Median round trip | Median frames waited |
| --- | --- | --- |
| Nearby (`camera_move`, 1.5 blocks + 10°) | ~0.2 s | 4 |
| Far teleport (120 blocks) | ~0.45 s (max ~1.1 s) | ~10 |
| First frame of a session | ~0.7 s | 18 |
| Frame after `patch_blocks` | ~0.75 s | — |

## Session lifecycle

The first camera request starts a session. It saves the client's pause-on-focus-loss, HUD, view bobbing, camera type, render distance and window size, then hides the HUD, disables bobbing, and resizes a windowed client to 1920×1080. The session ends and restores those options on `camera_release`, when a batch capture or new submission starts, after 120 s idle, or when the world closes. The pose is kept between sessions. Without a pose, the first frame uses the current job's first view, or the generated exterior view.

## Locking

Batch jobs, live camera frames, patches, snapshots and walking tests share one exclusive lock. Anything that arrives while another holds it is refused with "A job or camera request is active", and a camera frame is refused during a running submission or recapture. `camera_pick` and `camera_state` only read client state and never wait for the lock.

## Exact FOV

The spectator player flies, and `AbstractClientPlayer.getFieldOfViewModifier()` scales the FOV by 1.1 while flying. The mod now sets the requested FOV directly through `ViewportEvent.ComputeFov`, for both live frames and batch captures. `verify_camera.py` checks this against rendered pixels: a gold block edge rendered at row 378, where a true 70° projection predicts 377.6 and the old 1.1× behaviour gives 397. **Batch captures are therefore slightly tighter than on earlier builds.**

## Live patches

`patch_blocks(ops)` applies edits on the server thread in one call:

```json
[{"op": "set", "pos": [7, 1, 1], "block": "oak_door", "properties": {"half": "lower", "facing": "north", "open": "true"}},
 {"op": "fill", "start": [2, 0, 2], "end": [14, 0, 12], "block": "spruce_planks"},
 {"op": "clear", "start": [8, 1, 5], "end": [8, 2, 6]}]
```

- All operations are validated first: registry IDs, properties, and integer positions inside the placed structure's bounds. A patch call covers at most 262,144 positions, and view pads can't be patched in.
- Blocks use the placement flags (clients updated, known shape, no drops), so neighbours don't reshape. Give fences, panes and stairs explicit properties. Positions that already hold the identical state are skipped.
- The job reports `dirty: true` and a `patches` count. `export_structure` refuses a dirty revision.
- `snapshot_structure()` reads the live world back over the revision's own block records plus every patched position. Sparse space stays unspecified, and patched air becomes explicit air. The snapshot validates the result, atomically replaces the revision's `structure.nbt`, updates its SHA-256 and clears `dirty`.
- Patch state belongs to the lab world, not a job. A `recapture_views` after patching carries `dirty` forward, and the next `submit_structure` resets it.

Treat patches as fast experiments. Fold fixes that should last back into the generator, because the next submission replaces the whole build.

## Verification

```powershell
.\.venv\Scripts\python.exe scripts/launch_hidden.py --scenario lab --directory artifacts/camera-lab
$env:STRUCTURELAB_CONNECTION = (Resolve-Path artifacts/camera-lab/structurelab/connection.json).Path
.\.venv\Scripts\python.exe scripts/verify_camera.py artifacts/camera-verify
```

The script drives the real MCP server and checks each of the following:

- A `capture=false` submission ends in `placed`.
- The crosshair and `camera_pick` agree with a known block, and the FOV is exact.
- Near and far latency are measured.
- A patch is visible in the next frame and in `inspect_blocks`.
- Export is refused while the revision is dirty and succeeds after a snapshot.
- Out-of-bounds patches are rejected.
- `camera_save_view` feeds a recapture.
- The camera is refused during that recapture.
- The batch capture ends the live session.

It writes `report.json` and sample frames. `pytest` covers pose math, argument translation, contact-sheet assembly and view-sidecar merging.
