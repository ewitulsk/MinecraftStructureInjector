import math

import pytest

from structurelab import camera
from structurelab.builder import Structure


def close(a, b, tol=1e-6):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def test_forward_conventions():
    assert close(camera.forward(0, 0), (0, 0, 1))
    assert close(camera.forward(-90, 0), (1, 0, 0))
    assert close(camera.forward(90, 0), (-1, 0, 0))
    assert close(camera.forward(0, 90), (0, -1, 0))  # positive pitch looks down


def test_look_at_matches_builder():
    feet, target = (3.5, 2.0, -4.0), (10.0, 1.0, 7.5)
    expected = Structure.look_at(feet, target)
    actual = camera.look_at((feet[0], feet[1] + camera.EYE_HEIGHT, feet[2]), target)
    assert actual == pytest.approx(expected)


def test_look_at_points_forward_at_target():
    eye, target = (1, 20, 1), (12, 3, -8)
    angles = camera.look_at(eye, target)
    direction = [t - e for t, e in zip(target, eye)]
    length = math.hypot(*direction)
    assert close(camera.forward(angles["yaw"], angles["pitch"]), [d / length for d in direction])
    with pytest.raises(ValueError):
        camera.look_at(eye, eye)


def test_orbit_distance_and_aim():
    target = (10, 5, 10)
    pose = camera.orbit(target, 20, -135, 30)
    assert math.dist(pose["pos"], target) == pytest.approx(20)
    assert camera.look_at(pose["pos"], target) == pytest.approx({"yaw": -135, "pitch": 30})
    assert pose["pos"][1] > target[1]  # looking down means the eye is above the target


def test_frame_fits_bounding_sphere():
    pose = camera.frame([0, 0, 0], [9, 4, 19], -45, 30, 70, margin=1.0)
    assert pose["center"] == [5, 2.5, 10]
    radius = math.dist([0, 0, 0], [10, 5, 20]) / 2
    assert math.dist(pose["pos"], pose["center"]) == pytest.approx(radius / math.sin(math.radians(35)))
    assert camera.look_at(pose["pos"], pose["center"]) == pytest.approx({"yaw": -45, "pitch": 30})


def test_sweep_spacing():
    poses = camera.sweep((0, 0, 0), 4, 10, 20, start_azimuth=10)
    assert [p["yaw"] for p in poses] == [10, 100, 190, 280]
    with pytest.raises(ValueError):
        camera.sweep((0, 0, 0), 1, 10, 20)


def test_merge_view_adds_and_replaces_angles():
    pose = {"pos": [4.5, 3.62, 6.5], "yaw": -30.123, "pitch": 12.0, "fov": 70.0}
    views = camera.merge_view([], "porch", "north", pose, label="Porch")
    assert views == [{"id": "porch", "label": "Porch", "position": [4.5, 2.0, 6.5], "spawn": False,
                      "eye_height": 1.62, "angles": [{"id": "north", "yaw": -30.12, "pitch": 12.0, "fov": 70}]}]
    views = camera.merge_view(views, "porch", "south", dict(pose, yaw=150))
    views = camera.merge_view(views, "porch", "north", dict(pose, pitch=45))
    assert [(a["id"], a["pitch"]) for a in views[0]["angles"]] == [("south", 12.0), ("north", 45)]
    with pytest.raises(ValueError, match="already exists"):
        camera.merge_view(views, "porch", "up", dict(pose, pos=[0, 3.62, 0]))
    with pytest.raises(ValueError):
        camera.merge_view(views, "bad id", "a", pose)


def test_merge_view_converts_single_angle_pad():
    legacy = [{"id": "spawn", "position": [-8, 7, -8], "yaw": -45, "pitch": 25}]
    views = camera.merge_view(legacy, "spawn", "close", {"pos": [-8, 8.62, -8], "yaw": 0, "pitch": 0, "fov": 70})
    assert [a["id"] for a in views[0]["angles"]] == ["default", "close"]
    assert "yaw" not in views[0] and legacy[0]["yaw"] == -45
