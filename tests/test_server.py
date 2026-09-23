import io
import math
import json

import pytest
from PIL import Image as PILImage

from structurelab import server


@pytest.fixture
def lab(tmp_path, monkeypatch):
    """Fake mod bridge: records every RPC and answers from a per-op handler table."""
    connection = tmp_path / "connection.json"
    connection.write_text(json.dumps({"url": "http://127.0.0.1:12345/rpc", "token": "test"}))
    monkeypatch.setattr(server, "connection_path", connection)
    calls, handlers = [], {}

    def urlopen(request, timeout):
        body = json.loads(request.data)
        calls.append(body)
        return io.BytesIO(json.dumps(handlers[body["op"]](body)).encode())

    monkeypatch.setattr(server.urllib.request, "urlopen", urlopen)
    return calls, handlers


def frame_handler(tmp_path):
    count = {"n": 0}

    def camera(body):
        count["n"] += 1
        file = tmp_path / f"frame-{count['n']}.png"
        PILImage.new("RGB", (body.get("width", 1024), 256), "gray").save(file)
        pose = {"pos": body.get("pos", [0, 0, 0]), "yaw": body.get("yaw", 0), "pitch": body.get("pitch", 0), "fov": 70}
        return {"file": str(file), "pose": pose, "crosshair": {"hit": False}, "sequence": count["n"]}
    return camera


def test_failed_job_remains_pollable(lab):
    calls, handlers = lab
    failed = {"revision": "test-revision", "state": "failed", "error": "Invalid block", "captures": []}
    handlers["job"] = lambda body: failed
    assert server.job_status("test-revision") == failed


def test_submit_passes_capture_flag(lab, tmp_path):
    calls, handlers = lab
    handlers["submit"] = lambda body: {"revision": "r", "state": "validating"}
    server.submit_structure(str(tmp_path / "a.nbt"), capture=False)
    assert calls[-1]["capture"] is False
    server.submit_structure(str(tmp_path / "a.nbt"))
    assert calls[-1]["capture"] is True


def test_export_accepts_placed_and_refuses_dirty(lab, tmp_path):
    calls, handlers = lab
    job = {"revision": "r", "state": "placed", "dirty": True, "directory": str(tmp_path)}
    handlers["job"] = lambda body: job
    with pytest.raises(ValueError, match="snapshot_structure"):
        server.export_structure("r", str(tmp_path / "out.nbt"))
    job["state"] = "capturing"
    with pytest.raises(ValueError, match="placed or captured"):
        server.export_structure("r", str(tmp_path / "out.nbt"))


def test_camera_set_drops_unset_fields_and_returns_image(lab, tmp_path):
    calls, handlers = lab
    handlers["camera"] = frame_handler(tmp_path)
    image, meta = server.camera_set(pos=[1, 2, 3], yaw=-90)
    assert calls[-1] == {"op": "camera", "pos": [1, 2, 3], "yaw": -90, "width": 1024, "hi_res": False}
    assert str(image.path) == meta["file"]
    server.camera_move(forward=2, yaw_delta=15)
    assert calls[-1]["forward"] == 2 and calls[-1]["yaw_delta"] == 15 and "pos" not in calls[-1]


def test_camera_look_at_uses_current_pose(lab, tmp_path):
    calls, handlers = lab
    handlers["camera"] = frame_handler(tmp_path)
    handlers["camera_state"] = lambda body: {"session": True, "pose": {"pos": [0, 10, 0], "yaw": 0, "pitch": 0, "fov": 70}}
    server.camera_look_at([10, 10, 0])
    assert calls[-1]["pos"] == [0, 10, 0]
    assert calls[-1]["yaw"] == pytest.approx(-90) and calls[-1]["pitch"] == pytest.approx(0)
    handlers["camera_state"] = lambda body: {"session": False, "pose": None}
    with pytest.raises(ValueError, match="No camera pose"):
        server.camera_look_at([1, 1, 1])


def test_camera_sweep_builds_contact_sheet(lab, tmp_path):
    calls, handlers = lab
    handlers["camera"] = frame_handler(tmp_path)
    image, summary = server.camera_sweep([5, 5, 5], count=5, radius=10, tile_width=256)
    assert [c["op"] for c in calls] == ["camera"] * 5 and all("fov" not in c for c in calls)
    assert (summary["columns"], summary["rows"]) == (3, 2)
    with PILImage.open(summary["file"]) as sheet:
        assert sheet.size == (3 * 256, 2 * 256)


def test_camera_save_view_writes_sidecar(lab, tmp_path):
    calls, handlers = lab
    handlers["camera_state"] = lambda body: {"pose": {"pos": [2, 5.62, 3], "yaw": 10, "pitch": 20, "fov": 60}}
    path = tmp_path / "build.views.json"
    server.camera_save_view(str(path), "porch", "a")
    server.camera_save_view(str(path), "porch", "b")
    views = json.loads(path.read_text())
    assert views[0]["position"] == [2, 4.0, 3] and [a["id"] for a in views[0]["angles"]] == ["a", "b"]


def test_patch_and_snapshot_forward_to_mod(lab):
    calls, handlers = lab
    handlers["patch"] = lambda body: {"changed": 1}
    handlers["snapshot"] = lambda body: {"revision": "r", "dirty": False}
    ops = [{"op": "set", "pos": [1, 1, 1], "block": "stone"}]
    assert server.patch_blocks(ops) == {"changed": 1}
    assert calls[-1] == {"op": "patch", "ops": ops}
    server.snapshot_structure()
    assert calls[-1] == {"op": "snapshot"}


def test_bridge_errors_surface(lab):
    calls, handlers = lab
    handlers["camera"] = lambda body: {"error": "IllegalStateException: A job or camera request is active"}
    with pytest.raises(RuntimeError, match="job or camera request is active"):
        server.camera_set(yaw=0)


def test_route_points_splits_falls_and_climbs():
    path = [[10, 3.0, 10], [11, 3.0, 10], [12, 12.0, 10], [13, 12.0, 10], [14, 3.5, 10]]
    points = server.route_points(path, max_gap=3.0)
    assert points[0] == [10.5, 3.0, 10.5] and points[-1] == [14.5, 3.5, 10.5]
    assert all(math.dist(a, b) <= 3.0 + 1e-9 for a, b in zip(points, points[1:]))
    # Climbs rise in the lower column before stepping over; falls step off first, then descend.
    climb = [p for p in points if p[1] not in (3.0, 12.0, 3.5)]
    assert climb[0][0] == 11.5 and climb[-1][0] == 14.5


def test_verify_route_walks_the_found_path(lab):
    calls, handlers = lab
    handlers["reachability"] = lambda body: {"targets": {"target": {"reached": True, "path": [[1, 3.0, 1], [2, 3.0, 1]]}}}
    handlers["walk_route"] = lambda body: {"passed": True, "reached": 2, "total": 2, "jumps": 0, "climb_ticks": 0,
                                           "method": "native", "trace": []}
    result = server.verify_route([[1, 3, 1]], [2, 3, 1], bounds_min=[0, 0, 0], bounds_max=[5, 5, 5])
    assert result["walked"] and result["points"] == 2
    assert calls[0]["bounds"] == {"min": [0, 0, 0], "max": [5, 5, 5]} and calls[0]["targets"] == {"target": [2, 3, 1]}
    assert calls[1] == {"op": "walk_route", "positions": [[1.5, 3.0, 1.5], [2.5, 3.0, 1.5]], "jump": True}
    handlers["reachability"] = lambda body: {"targets": {"target": {"reached": False}}}
    assert server.verify_route([[1, 3, 1]], [9, 3, 9]) == {"reachable": False, "walked": False}


def test_analyze_reachability_renders_map(lab, tmp_path):
    calls, handlers = lab
    handlers["reachability"] = lambda body: {
        "reachable": 3, "escapes": 1, "bounds": [[0, 0, 0], [4, 10, 4]], "bad_starts": [], "escape_samples": [],
        "targets": {"top": {"reached": True}},
        "cells": [[1, 3.0, 1], [2, 3.0, 1], [2, 6.0, 1], [6, 3.0, 1]]}
    image, summary = server.analyze_reachability([[1, 3, 1]], targets={"top": [2, 6, 1]}, image_path=str(tmp_path / "r.png"))
    assert calls[-1]["include_cells"] is True and "cells" not in summary
    with PILImage.open(summary["image"]) as im:
        assert im.size[0] > 0
    [only] = server.analyze_reachability([[1, 3, 1]], jump=False)
    assert calls[-1]["jump"] is False and calls[-1]["include_cells"] is False
    with pytest.raises(ValueError):
        server.analyze_reachability([[1, 3, 1]], bounds_min=[0, 0, 0])
