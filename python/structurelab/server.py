"""MCP entry point. All tool results come from the running game or revision files."""
from __future__ import annotations
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import urllib.request
import urllib.error
import zipfile
from mcp.server.fastmcp import FastMCP, Image
import nbtlib
from PIL import Image as PILImage, ImageDraw
from . import camera
from .builder import Structure
from .example import house

mcp = FastMCP("Minecraft Structure Lab")
DEFAULT_INSTANCE = Path(os.environ.get("APPDATA", "~")) / "ModrinthApp/profiles/NeoForge 1.21.1"
connection_path = Path(os.environ.get("STRUCTURELAB_CONNECTION", str(DEFAULT_INSTANCE / "structurelab/connection.json")))


def rpc(op: str, **args):
    if not connection_path.exists():
        raise RuntimeError(f"Launch Minecraft with Structure Lab installed. Connection file missing: {connection_path}")
    connection = json.loads(connection_path.read_text(encoding="utf-8"))
    if not re.fullmatch(r"http://127\.0\.0\.1:\d+/rpc", connection["url"]):
        raise ValueError("Only a localhost mod connection is allowed")
    request = urllib.request.Request(connection["url"], data=json.dumps(dict(op=op, **args)).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + connection["token"]})
    try:
        with urllib.request.urlopen(request, timeout=100) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(exc.read().decode()) from exc
    if result.get("error") and "revision" not in result:
        raise RuntimeError(result["error"])
    return result


def require_revision(revision: str):
    job = rpc("job")
    if job["revision"] != revision:
        raise ValueError("Stale revision: another structure has been submitted")
    return job


@mcp.tool()
def lab_status() -> dict:
    """Get world identity, limits, connection readiness, and active job progress."""
    return rpc("status")


@mcp.tool()
def list_blocks(query: str = "") -> dict:
    """Find up to 200 block IDs and their valid properties from the live game."""
    return rpc("blocks", query=query)


@mcp.tool()
def inspect_player_clearance(positions: list[list[float]]) -> dict:
    """Check native collision clearance and support for a standing player at relative feet positions.

    This samples a 0.6 x 1.8 block body. It is a static check, not a movement simulation.
    """
    return rpc("clearance", positions=positions)


@mcp.tool()
def test_walking_route(positions: list[list[float]]) -> dict:
    """Test a route using native server-player collision and stair movement, without jumping.

    Hidden lab only, after placement finishes ('placed' or 'complete'). Positions are relative feet coordinates,
    at most four metres apart. Restores the player's position and mode afterwards.
    This exercises native movement, not keyboard input or a full gameplay simulation.
    """
    return rpc("walk_route", positions=positions)


@mcp.tool()
def validate_structure(path: str) -> dict:
    """Validate an existing compressed NBT structure against the game's registry and limits."""
    return rpc("validate", path=str(Path(path).resolve()))


@mcp.tool()
def submit_structure(path: str, views_path: str | None = None, capture: bool = True) -> dict:
    """Replace the active structure and automatically capture all angles. Returns a job immediately.

    Optional views JSON is a list of {id,label,position:[x,y,z],spawn,angles:[{id,yaw,pitch}]}.
    Coordinates are relative to structure origin; position is feet height, eye_height defaults to 1.62.
    Embedded view pads are extracted automatically. Poll job_status until complete or failed.
    With capture=false the job stops at 'placed' once the blocks are in the world (seconds, not minutes);
    then look around with the camera_* tools, and walk, inspect, patch or export as usual.
    """
    args = {"path": str(Path(path).resolve()), "capture": capture}
    if views_path:
        args["views"] = json.loads(Path(views_path).read_text(encoding="utf-8"))
    return rpc("submit", **args)


@mcp.tool()
def job_status(revision: str) -> dict:
    """Read progress for this exact revision; rejects stale job IDs."""
    return require_revision(revision)


@mcp.tool()
def recapture_views(revision: str, views_path: str | None = None) -> dict:
    """Capture the placed build without replacing blocks. Returns a new revision and capture set.

    Optional sidecar defines the replacement set of viewpoints; omitted reuses all current views.
    After success, old screenshots are deleted using the normal retention policy.
    """
    require_revision(revision)
    args = {"revision": revision}
    if views_path:
        args["views"] = json.loads(Path(views_path).read_text(encoding="utf-8"))
    return rpc("recapture", **args)


@mcp.tool()
def cancel_job(revision: str) -> dict:
    """Request cancellation of the current revision."""
    require_revision(revision)
    return rpc("cancel")


@mcp.tool()
def list_captures(revision: str, offset: int = 0, limit: int = 20) -> dict:
    """List labeled screenshot metadata without returning all image bytes."""
    if offset < 0 or not 1 <= limit <= 100:
        raise ValueError("offset >= 0; limit between 1 and 100")
    job = require_revision(revision)
    return {"revision": revision, "state": job["state"], "total": len(job["captures"]), "captures": job["captures"][offset:offset+limit]}


@mcp.tool()
def get_capture(revision: str, view_id: str, angle_id: str) -> Image:
    """Return a real 1920x1080 Minecraft screenshot as MCP image content."""
    job = require_revision(revision)
    item = next((c for c in job["captures"] if c["id"] == view_id and c["angle"] == angle_id), None)
    if item is None:
        raise ValueError("This viewpoint has no completed capture")
    return Image(path=str(Path(job["directory"]) / item["file"]))


@mcp.tool()
def inspect_blocks(positions: list[list[int]]) -> dict:
    """Read authoritative block states at relative positions, for placement and cleanup verification."""
    if len(positions) > 1000:
        raise ValueError("At most 1000 positions")
    return rpc("inspect", positions=positions)


@mcp.tool()
def generate_structure(output_path: str, size: list[int], operations: list[dict], views: list[dict] | None = None) -> dict:
    """Generate NBT from set/fill/room operations; no Python code execution required.

    set: {op:'set',pos:[x,y,z],block:'minecraft:stone',properties:{}}
    fill: {op:'fill',start:[x,y,z],end:[x,y,z],block:'minecraft:stone'}
    room: {op:'room',start:[x,y,z],end:[x,y,z],wall:'oak_planks',floor:'stone',roof:'oak_planks'}
    A views list uses the submit_structure schema. Use the Python Structure library for typed block entities.
    """
    if len(size) != 3 or size[0]*size[1]*size[2] > 16_000_000:
        raise ValueError("Volume limit is 16,000,000 positions")
    result = Structure(tuple(size))
    for operation in operations:
        op = dict(operation)
        name = op.pop("op")
        if name == "set": result.set(**op)
        elif name == "fill": result.fill(**op)
        elif name == "room": result.room(**op)
        else: raise ValueError(f"Unknown operation: {name}")
    result.views = views or []
    return result.save(output_path)


@mcp.tool()
def generate_example_house(output_path: str, revision: int = 1) -> dict:
    """Generate the furnished house fixture. Revision 2 removes the gold sentinel and changes bedroom carpet."""
    if revision not in (1, 2):
        raise ValueError("Example revisions are 1 and 2")
    return house(output_path, revision)


@mcp.tool()
def export_structure(revision: str, output_path: str, namespace: str = "lab_export", name: str = "house") -> dict:
    """Export a verified revision as clean NBT plus a vanilla 1.21.1 datapack ZIP. No lab blocks survive."""
    job = require_revision(revision)
    if job["state"] not in ("placed", "complete"):
        raise ValueError("Only placed or captured revisions can be exported")
    if job.get("dirty"):
        raise ValueError("The live world has unsaved patches; call snapshot_structure first")
    if not re.fullmatch(r"[a-z0-9_]+", namespace) or not re.fullmatch(r"[a-z0-9_]+", name):
        raise ValueError("Use lowercase letters, digits, and underscores for namespace/name")
    source = Path(job["directory"]) / "structure.nbt"
    data = nbtlib.load(source)
    dependencies = sorted({str(s["Name"]).split(":")[0] for s in data["palette"]} - {"minecraft"})
    if "structurelab" in dependencies:
        raise ValueError("Export contains Structure Lab blocks")
    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output)
    pack = output.with_suffix(".zip")
    with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("pack.mcmeta", json.dumps({"pack": {"description": "Structure Lab clean export for Minecraft 1.21.1", "pack_format": 48}}))
        z.write(output, f"data/{namespace}/structure/{name}.nbt")
    return {"nbt": str(output), "datapack": str(pack), "dependencies": dependencies,
            "place_command": f"/place template {namespace}:{name} ~ ~ ~", "revision": revision}


@mcp.tool()
def patch_blocks(ops: list[dict]) -> dict:
    """Edit the placed build in place, in milliseconds, without clearing or re-placing it.

    set: {op:'set',pos:[x,y,z],block:'oak_door',properties:{half:'lower',open:'true'}}
    fill: {op:'fill',start:[x,y,z],end:[x,y,z],block:'stone'}
    clear: {op:'clear',start:[x,y,z],end:[x,y,z]}
    Positions are relative and must lie inside the placed structure's bounds; at most 262,144 per call.
    All operations are validated before any block changes. Neighbour shapes are not updated (as in placement),
    so give connecting blocks explicit properties. Patches mark the revision dirty: call snapshot_structure before
    export. Fold lasting fixes back into the generator, since the next submit_structure replaces patched blocks.
    """
    return rpc("patch", ops=ops)


@mcp.tool()
def snapshot_structure() -> dict:
    """Write the live world (the revision's blocks plus every patched position) back into the revision's NBT.

    Clears the dirty flag so export_structure includes the patches. Patched air stays explicit air.
    """
    return rpc("snapshot")


def _camera_request(**args) -> dict:
    return rpc("camera", **{k: v for k, v in args.items() if v is not None})


def _frame(**args) -> list:
    meta = _camera_request(**args)
    return [Image(path=meta["file"]), meta]


def _current_pose() -> dict:
    pose = rpc("camera_state").get("pose")
    if not pose:
        raise ValueError("No camera pose yet; call camera_set or camera_frame first")
    return pose


@mcp.tool(structured_output=False)
def camera_set(pos: list[float] | None = None, yaw: float | None = None, pitch: float | None = None,
               fov: float | None = None, width: int = 1024, hi_res: bool = False,
               render_distance: int | None = None) -> list:
    """Place the live camera and return one rendered frame plus metadata, typically well under a second.

    pos is the EYE position relative to the structure origin (feet + 1.62). Yaw 0 looks toward +Z, -90 toward +X;
    positive pitch looks down; fov is vertical degrees (30-110). Omitted values keep the current pose.
    Metadata has the pose, forward vector, crosshair block (position, state, face) and the frame's file path.
    The image is scaled to `width` px (256-1920); hi_res returns the full framebuffer (1920x1080).
    Works after submit_structure reaches 'placed' or 'complete'; refused while a job is running.
    """
    return _frame(pos=pos, yaw=yaw, pitch=pitch, fov=fov, width=width, hi_res=hi_res, render_distance=render_distance)


@mcp.tool(structured_output=False)
def camera_move(forward: float = 0, right: float = 0, up: float = 0, yaw_delta: float = 0, pitch_delta: float = 0,
                width: int = 1024, hi_res: bool = False) -> list:
    """Move the live camera relative to its current pose and return a frame.

    forward/right are horizontal blocks along the current heading and up is +Y; the yaw/pitch deltas are applied
    after the move. Positive yaw_delta turns right; positive pitch_delta looks further down.
    """
    return _frame(forward=forward, right=right, up=up, yaw_delta=yaw_delta, pitch_delta=pitch_delta,
                  width=width, hi_res=hi_res)


@mcp.tool(structured_output=False)
def camera_look_at(target: list[float], pos: list[float] | None = None, fov: float | None = None,
                   width: int = 1024, hi_res: bool = False) -> list:
    """Aim at a relative point (a block centre is [x+0.5, y+0.5, z+0.5]), from the current or a new eye pos."""
    eye = pos or _current_pose()["pos"]
    return _frame(pos=eye, fov=fov, width=width, hi_res=hi_res, **camera.look_at(eye, target))


@mcp.tool(structured_output=False)
def camera_orbit(target: list[float], radius: float, azimuth: float, elevation: float = 25,
                 fov: float | None = None, width: int = 1024, hi_res: bool = False) -> list:
    """Place the camera on a sphere around target, looking at it. azimuth is the view yaw, elevation the pitch."""
    return _frame(fov=fov, width=width, hi_res=hi_res, **camera.orbit(target, radius, azimuth, elevation))


@mcp.tool(structured_output=False)
def camera_frame(bbox_min: list[int], bbox_max: list[int], yaw: float = -45, pitch: float = 30, fov: float = 70,
                 width: int = 1024, hi_res: bool = False) -> list:
    """Fit an inclusive relative block box (one room, or the whole build) in view from the given direction."""
    pose = camera.frame(bbox_min, bbox_max, yaw, pitch, fov)
    return _frame(pos=pose["pos"], yaw=yaw, pitch=pitch, fov=fov, width=width, hi_res=hi_res)


@mcp.tool()
def camera_pick(points: list[list[float]]) -> dict:
    """Map points of the last frame to blocks. Each point is [u,v] from 0 to 1, origin at the image's top-left.

    Returns the block position, state, face and distance under each point (up to 64), from the live client world.
    """
    return rpc("camera_pick", points=points)


@mcp.tool(structured_output=False)
def camera_sweep(target: list[float], count: int = 8, radius: float = 24, elevation: float = 25,
                 start_azimuth: float = 0, fov: float | None = None, tile_width: int = 480) -> list:
    """Orbit a target in `count` (2-16) evenly spaced steps and return one labelled contact-sheet image."""
    if not 256 <= tile_width <= 960:
        raise ValueError("tile_width must be between 256 and 960")
    frames = [_camera_request(fov=fov, width=tile_width, **pose)
              for pose in camera.sweep(target, count, radius, elevation, start_azimuth)]
    columns = math.ceil(math.sqrt(count))
    rows = math.ceil(count / columns)
    sheet = None
    for i, meta in enumerate(frames):
        with PILImage.open(meta["file"]) as tile:
            if sheet is None:
                sheet = PILImage.new("RGB", (columns * tile.width, rows * tile.height), "black")
                draw = ImageDraw.Draw(sheet)
            x, y = (i % columns) * tile.width, (i // columns) * tile.height
            sheet.paste(tile.convert("RGB"), (x, y))
        draw.text((x + 6, y + 4), f"#{i} yaw {meta['pose']['yaw']:.0f} pitch {meta['pose']['pitch']:.0f}", fill="white")
    out = Path(frames[-1]["file"]).parent / f"sweep-{frames[-1]['sequence'] % 16}.png"
    sheet.save(out)
    summary = {"file": str(out), "columns": columns, "rows": rows,
               "tiles": [{"index": i, "pose": f["pose"], "crosshair": f["crosshair"]} for i, f in enumerate(frames)]}
    return [Image(path=str(out)), summary]


@mcp.tool()
def camera_save_view(views_path: str, view_id: str, angle_id: str, label: str | None = None, spawn: bool = False) -> dict:
    """Add the current camera pose to a views JSON sidecar, so batch submit/recapture keeps it as a regression view.

    A new view_id becomes a new pad; an existing view_id at the same position gains (or replaces) the angle.
    """
    pose = _current_pose()
    path = Path(views_path).resolve()
    views = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    views = camera.merge_view(views, view_id, angle_id, pose, label=label, spawn=spawn)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(views, indent=2), encoding="utf-8")
    return {"views_path": str(path), "views": len(views), "view": next(v for v in views if v["id"] == view_id)}


@mcp.tool()
def camera_state() -> dict:
    """Current live-camera pose, session flag, frame count and last frame path."""
    return rpc("camera_state")


@mcp.tool()
def camera_release() -> dict:
    """End the live-camera session and restore the window size and options. The pose is kept for next time."""
    return rpc("camera_release")


def main():
    global connection_path
    parser = argparse.ArgumentParser()
    parser.add_argument("--connection", type=Path, default=connection_path)
    args = parser.parse_args()
    connection_path = args.connection.resolve()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
