"""Integration test for the live camera, placement without capture, live patches and snapshots.

Run against a hidden lab (see docs/BACKGROUND_TESTING.md) through a real MCP stdio client:
    python scripts/verify_camera.py [evidence-dir]
Measures per-frame latency, checks exact FOV against rendered pixels, and checks the camera lock.
"""
import asyncio
import base64
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time
import nbtlib
from PIL import Image as PILImage
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

GOLD = [18, 2, 15]  # house revision 1 sentinel column: x=18, z=15, y=0..3


def gold_top_row(path):
    """Top-most row of gold pixels near the image's horizontal centre."""
    with PILImage.open(path) as image:
        image = image.convert("RGB")
        w, h = image.size
        rows = [y for y in range(h) for x in range(int(w * 0.47), int(w * 0.53), 2)
                if (lambda r, g, b: r > 150 and g > 110 and b < 90 and r - b > 100)(*image.getpixel((x, y)))]
    return (min(rows) if rows else None), h


async def main():
    evidence = Path(sys.argv[1] if len(sys.argv) > 1 else "artifacts/camera-verify").resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    report = {}
    params = StdioServerParameters(command=sys.executable, args=["-m", "structurelab.server"], env=dict(os.environ))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def raw(name, **args):
                return await session.call_tool(name, args)

            async def call(name, **args):
                r = await raw(name, **args)
                if r.isError:
                    raise RuntimeError(f"{name}: {r.content}")
                return json.loads(next(c.text for c in r.content if c.type == "text"))

            async def shot(name, save=None, **args):
                start = time.monotonic()
                r = await raw(name, **args)
                if r.isError:
                    raise RuntimeError(f"{name}: {r.content}")
                images = [c for c in r.content if c.type == "image"]
                assert len(images) == 1, r.content
                meta = json.loads(next(c.text for c in r.content if c.type == "text"))
                meta["round_trip_ms"] = round((time.monotonic() - start) * 1000)
                if save:
                    (evidence / save).write_bytes(base64.b64decode(images[0].data))
                return meta

            async def wait(revision, states):
                start = time.monotonic()
                while True:
                    job = await call("job_status", revision=revision)
                    if job["state"] in states + ["failed", "cancelled"]:
                        return job, time.monotonic() - start
                    if time.monotonic() - start > 300:
                        raise TimeoutError(job)
                    await asyncio.sleep(0.25)

            assert (await call("lab_status"))["lab_world"]
            fixture = await call("generate_example_house", output_path=str(evidence / "house.nbt"), revision=1)

            # Phase 0: placement without capture.
            job = await call("submit_structure", path=fixture["path"], views_path=fixture["views_path"], capture=False)
            job, seconds = await wait(job["revision"], ["placed"])
            assert job["state"] == "placed" and job["captured"] == 0 and not job["captures"], job
            report["placed_seconds"] = round(seconds, 2)
            revision = job["revision"]

            # Phase 1/2: look at the gold sentinel; the crosshair and centre pick must land on it.
            first = await shot("camera_look_at", save="look-gold.png", target=[18.5, 2.5, 15.5], pos=[26, 6, 8])
            assert first["crosshair"]["pos"] == GOLD and first["crosshair"]["block"] == "minecraft:gold_block", first
            pick = await call("camera_pick", points=[[0.5, 0.5], [0.02, 0.02]])
            assert pick["hits"][0]["pos"] == GOLD, pick
            report["first_frame"] = {k: first[k] for k in ("round_trip_ms", "elapsed_ms", "frames_waited", "far", "width", "height")}

            # Exact FOV: the gold column's top edge must land on the row a true 70-degree projection predicts.
            eye, fov = [18.5, 2.0, 5.5], 70
            meta = await shot("camera_set", save="fov-70.png", pos=eye, yaw=0, pitch=0, fov=fov, hi_res=True)
            row, height = gold_top_row(meta["file"])
            elevation = (4 - eye[1]) / (15 - eye[2])
            predicted = (0.5 - elevation / math.tan(math.radians(fov / 2)) / 2) * height
            flying = (0.5 - elevation / math.tan(math.radians(fov * 1.1 / 2)) / 2) * height
            report["fov"] = {"requested": fov, "measured_top_row": row, "predicted_row": round(predicted, 1),
                             "row_if_1.1x": round(flying, 1)}
            assert row is not None and abs(row - predicted) <= 4, report["fov"]

            # Latency: short relative moves, then far teleports.
            near = [await shot("camera_move", forward=1.5, yaw_delta=10, width=768) for _ in range(10)]
            far = []
            for i in range(3):
                far.append(await shot("camera_set", pos=[-60 + 120 * (i % 2), 30, -60], yaw=-45, pitch=20, width=768))
            far.append(await shot("camera_orbit", target=[8, 3, 7], radius=22, azimuth=-150, elevation=30, save="orbit.png"))
            summarize = lambda frames: {"median_round_trip_ms": statistics.median(f["round_trip_ms"] for f in frames),
                                        "max_round_trip_ms": max(f["round_trip_ms"] for f in frames),
                                        "median_frames_waited": statistics.median(f["frames_waited"] for f in frames)}
            report["near_moves"], report["far_moves"] = summarize(near), summarize(far)
            framed = await shot("camera_frame", save="frame-house.png", bbox_min=[0, 0, 0], bbox_max=[18, 9, 16])
            report["frame_pose"] = framed["pose"]

            # Phase 3: patch the live world, see it, snapshot it, export it.
            patch = await call("patch_blocks", ops=[{"op": "set", "pos": [18, 3, 15], "block": "diamond_block"},
                                                    {"op": "fill", "start": [18, 0, 15], "end": [18, 1, 15], "block": "emerald_block"}])
            assert patch["changed"] == 3, patch
            seen = await shot("camera_look_at", save="patched.png", target=[18.5, 3.5, 15.5], pos=[26, 6, 8])
            assert seen["crosshair"]["block"] == "minecraft:diamond_block", seen["crosshair"]
            states = await call("inspect_blocks", positions=[[18, 3, 15], [18, 0, 15], [18, 2, 15]])
            assert "diamond" in states["[18,3,15]"] and "emerald" in states["[18,0,15]"] and "gold" in states["[18,2,15]"], states
            job = await call("job_status", revision=revision)
            assert job["dirty"] and job["patches"] == 1, job
            refused = await raw("export_structure", revision=revision, output_path=str(evidence / "export.nbt"))
            assert refused.isError and "snapshot_structure" in str(refused.content)
            bad = await raw("patch_blocks", ops=[{"op": "set", "pos": [99, 0, 0], "block": "stone"}])
            assert bad.isError and "outside" in str(bad.content)
            snap = await call("snapshot_structure")
            assert not snap["dirty"], snap
            exported = await call("export_structure", revision=revision, output_path=str(evidence / "export.nbt"))
            data = nbtlib.load(exported["nbt"])
            names = {str(p["Name"]) for p in data["palette"]}
            assert {"minecraft:diamond_block", "minecraft:emerald_block", "minecraft:gold_block"} <= names, names
            report["patch"] = {"changed": patch["changed"], "patched_frame_ms": seen["round_trip_ms"],
                               "snapshot_blocks": snap["blocks"], "export": exported["nbt"]}

            # camera_save_view -> the batch pipeline captures the saved pose.
            views_path = evidence / "saved.views.json"
            views_path.unlink(missing_ok=True)
            await shot("camera_look_at", target=[8, 2, 7], pos=[8, 6, -10])
            saved = await call("camera_save_view", views_path=str(views_path), view_id="agent", angle_id="front", spawn=True)
            sweep = await shot("camera_sweep", save="sweep.png", target=[8, 3, 7], count=4, radius=24, tile_width=320)
            assert len(sweep["tiles"]) == 4

            # Lock: a running batch job refuses camera frames; recapture uses the saved view.
            job = await call("recapture_views", revision=revision, views_path=str(views_path))
            blocked = await raw("camera_set", yaw=0)
            assert blocked.isError and "active" in str(blocked.content), blocked.content
            job, seconds = await wait(job["revision"], ["complete"])
            assert job["state"] == "complete" and job["captured"] == 1, job
            report["recapture_saved_view_seconds"] = round(seconds, 2)
            state = await call("camera_state")
            assert not state["session"], state  # batch capture ends the live session
            after = await shot("camera_move", up=1)
            assert after["far"], after  # first frame of a new session waits longer
            released = await call("camera_release")
            assert not released["session"]
            report["saved_view"] = saved["view"]
    (evidence / "report.json").write_text(json.dumps(report, indent=2))
    print("PASS:", json.dumps(report, indent=2))


asyncio.run(main())
