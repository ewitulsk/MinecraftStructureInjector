"""Live-camera pose math. Poses are eye positions relative to the structure origin, in Minecraft degrees.

Yaw 0 looks toward +Z and yaw -90 toward +X; positive pitch looks down. FOV is vertical, in degrees.
Absolute poses are computed here and sent to the mod; relative moves are applied in the mod against its stored pose.
"""
from __future__ import annotations
import math

EYE_HEIGHT = 1.62


def forward(yaw: float, pitch: float) -> tuple[float, float, float]:
    y, p = math.radians(yaw), math.radians(pitch)
    return (-math.sin(y) * math.cos(p), -math.sin(p), math.cos(y) * math.cos(p))


def look_at(eye, target) -> dict:
    """Yaw and pitch that point an eye at a target. Matches Structure.look_at for eye = feet + eye_height."""
    dx, dy, dz = (target[i] - eye[i] for i in range(3))
    if math.hypot(dx, dy, dz) < 1e-9:
        raise ValueError("Target coincides with the camera position")
    return {"yaw": math.degrees(math.atan2(-dx, dz)), "pitch": -math.degrees(math.atan2(dy, math.hypot(dx, dz)))}


def orbit(target, radius: float, azimuth: float, elevation: float) -> dict:
    """Eye on a sphere around target, looking at it. Azimuth is the camera yaw, elevation its (downward) pitch."""
    if not radius > 0:
        raise ValueError("radius must be positive")
    if not -90 <= elevation <= 90:
        raise ValueError("elevation must be between -90 and 90")
    f = forward(azimuth, elevation)
    return {"pos": [target[i] - f[i] * radius for i in range(3)], "yaw": azimuth, "pitch": elevation}


def frame(bbox_min, bbox_max, yaw: float, pitch: float, fov: float, margin: float = 1.05) -> dict:
    """Pose that fits an inclusive block-coordinate box in view: its bounding sphere fills the vertical FOV."""
    lo = [min(a, b) for a, b in zip(bbox_min, bbox_max)]
    hi = [max(a, b) + 1 for a, b in zip(bbox_min, bbox_max)]
    center = [(a + b) / 2 for a, b in zip(lo, hi)]
    radius = math.dist(lo, hi) / 2 * margin
    distance = radius / math.sin(math.radians(fov) / 2)
    f = forward(yaw, pitch)
    return {"pos": [center[i] - f[i] * distance for i in range(3)], "yaw": yaw, "pitch": pitch, "fov": fov,
            "center": center, "distance": distance}


def sweep(target, count: int, radius: float, elevation: float, start_azimuth: float = 0.0) -> list[dict]:
    """Evenly spaced orbit poses around a target."""
    if not 2 <= count <= 16:
        raise ValueError("count must be between 2 and 16")
    return [orbit(target, radius, start_azimuth + 360.0 * i / count, elevation) for i in range(count)]


def merge_view(views: list[dict], view_id: str, angle_id: str, pose: dict, *, label: str | None = None,
               spawn: bool = False) -> list[dict]:
    """Add the pose to a submit_structure views list, as a new pad or as an angle of a pad at the same position."""
    for name, value in (("view_id", view_id), ("angle_id", angle_id)):
        if not (1 <= len(value) <= 64 and all(c.isalnum() or c in "_-" for c in value) and value.isascii()):
            raise ValueError(f"{name} must be 1-64 letters, digits, '_' or '-'")
    eye = pose["pos"]
    position = [round(eye[0], 3), round(eye[1] - EYE_HEIGHT, 3), round(eye[2], 3)]
    angle = {"id": angle_id, "yaw": round(pose["yaw"], 2), "pitch": round(pose["pitch"], 2), "fov": round(pose["fov"])}
    views = [dict(v) for v in views]
    existing = next((v for v in views if v.get("id") == view_id), None)
    if existing is None:
        views.append({"id": view_id, "label": label or view_id, "position": position, "spawn": spawn,
                      "eye_height": EYE_HEIGHT, "angles": [angle]})
        return views
    if existing.get("eye_height", EYE_HEIGHT) != EYE_HEIGHT or \
            any(abs(a - b) > 1e-3 for a, b in zip(existing["position"], position)):
        raise ValueError(f"View '{view_id}' already exists at {existing['position']}; use a new view_id for this position")
    angles = existing.get("angles") or ([{"id": "default", "yaw": existing.pop("yaw"), "pitch": existing.pop("pitch")}]
                                        if "yaw" in existing else [])
    angles = [a for a in angles if a.get("id") != angle_id]
    existing["angles"] = angles + [angle]
    if label:
        existing["label"] = label
    if spawn:
        existing["spawn"] = True
    return views
