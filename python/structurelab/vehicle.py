"""Test harness for Sable physics vehicles in a modded hidden lab.

Place a structure, assemble it into a physics body, then act on it as a survival player through the real client
(right-clicks on seats, doors, trapdoors and typewriters; keyboard input) and measure the body's motion. Blocks of a
body live in a Sable plot: `Body.plot(pos)` maps structure coordinates to plot coordinates for inspection and use.
"""
from __future__ import annotations
import math
import time
from dataclasses import dataclass
from .server import rpc


def command(line: str) -> list[str]:
    return rpc("command", command=line)["output"]


def bodies() -> list[dict]:
    return rpc("sublevels")["sublevels"]


def clear_bodies(quiet_checks: int = 4, timeout: float = 20.0):
    """Remove every Sable body near the lab. Bodies saved in the world reload a few seconds after it opens, so
    this waits for several consecutive empty listings."""
    quiet, deadline = 0, time.monotonic() + timeout
    while time.monotonic() < deadline:
        if bodies():
            command("sable remove @e")
            quiet = 0
        else:
            quiet += 1
            if quiet >= quiet_checks:
                return
        time.sleep(0.5)
    raise RuntimeError("Sable bodies keep reappearing")


def submit(path: str, capture: bool = False) -> dict:
    rpc("submit", path=str(path), capture=capture)
    while True:
        job = rpc("job")
        if job["state"] in ("placed", "complete", "failed", "cancelled"):
            break
        time.sleep(0.3)
    if job["state"] != ("complete" if capture else "placed"):
        raise RuntimeError(f"Submission ended {job['state']}: {job['error']}")
    return job


@dataclass
class Body:
    uuid: str
    origin: tuple[int, int, int]   # plot position of structure (0,0,0)

    def state(self) -> dict:
        for b in bodies():
            if b["uuid"] == self.uuid:
                return b
        raise RuntimeError("Body no longer exists")

    def plot(self, p) -> list[int]:
        return [self.origin[i] + p[i] for i in range(3)]

    def blocks(self, *pts) -> dict:
        r = rpc("inspect", positions=[self.plot(p) for p in pts], absolute=True)
        return {tuple(p): v for p, v in zip(pts, r.values())}

    def block_entities(self, *pts) -> dict:
        r = rpc("block_entities", positions=[self.plot(p) for p in pts], absolute=True)
        return {tuple(p): v for p, v in zip(pts, r.values())}

    def use(self, p, face: str, hit=(0.5, 0.5, 0.5), sneak: bool = False) -> dict:
        q = self.plot(p)
        return rpc("use", pos=q, face=face, absolute=True, sneak=sneak, hit=[q[i] + hit[i] for i in range(3)])

    def world(self, p, local=(0.5, 0.5, 0.5)) -> list[float]:
        """Absolute world position of a point inside structure cell p (local offsets in the cell)."""
        st = self.state()
        qx, qy, qz, qw = st["orientation"]
        v = [self.plot(p)[i] + local[i] - st["rotation_point"][i] for i in range(3)]
        # Rotate v by the unit quaternion (x, y, z, w).
        tx = 2 * (qy * v[2] - qz * v[1]); ty = 2 * (qz * v[0] - qx * v[2]); tz = 2 * (qx * v[1] - qy * v[0])
        r = [v[0] + qw * tx + (qy * tz - qz * ty), v[1] + qw * ty + (qz * tx - qx * tz), v[2] + qw * tz + (qx * ty - qy * tx)]
        base = [st["pos"][0], st["pos"][1] - 60, st["pos"][2]]
        return [base[i] + r[i] for i in range(3)]

    def aim_use(self, p, local=(0.5, 0.5, 0.5), use: bool = True, sneak: bool = False) -> dict:
        """Look at a point of cell p from the player's current eye and click it only if the crosshair lands on it."""
        return rpc("aim", point=self.world(p, local), expect=self.plot(p), use=use, sneak=sneak)

    def integrity(self, structure) -> dict:
        """Blocks whose type differs from the source structure (popped off, broken, or replaced)."""
        pts = sorted(structure.blocks)
        found = {}
        for i in range(0, len(pts), 2000):
            chunk = pts[i:i + 2000]
            r = rpc("inspect", positions=[self.plot(p) for p in chunk], absolute=True)
            for p, v in zip(chunk, r.values()):
                found[p] = v.split("}")[0].replace("Block{", "")
        return {str(p): {"expected": structure.blocks[p][0], "found": found[p]} for p in pts if found[p] != structure.blocks[p][0]}


def assemble(path: str, size: tuple[int, int, int], structure_min=(0, 0, 0)) -> Body:
    """Place `path` at the lab origin and turn the placed box into one Sable body."""
    clear_bodies()
    rpc("tick", action="freeze")
    submit(path)
    o = (0, -60, 0)
    out = command("sable assemble area %d %d %d %d %d %d" % (o[0], o[1], o[2], o[0] + size[0] - 1, o[1] + size[1] - 1, o[2] + size[2] - 1))
    if not any("Assembled" in line for line in out):
        raise RuntimeError("Assembly failed: " + " ".join(out))
    # Identify the assembly while frozen: an autonomous vehicle can drive outside the
    # origin-selection box before the old two-second post-unfreeze lookup finishes.
    listed = bodies()
    centre = [size[0] / 2, size[1] / 2, size[2] / 2]
    near = lambda b: all(abs(b["pos"][i] - centre[i]) < size[i] / 2 + 2 for i in range(3))
    assembled = [b for b in listed if near(b)]
    if len(assembled) != 1:
        raise RuntimeError(f"Expected one body, found {len(assembled)} (disconnected blocks become separate bodies)")
    b = assembled[0]
    for stray in [item for item in listed if item["uuid"] != b["uuid"]]:
        command(f"sable remove {stray['uuid']}")
    rpc("tick", action="unfreeze")
    command("sable paused false")
    time.sleep(2.0)
    origin = tuple(b["plot_min"][i] - structure_min[i] for i in range(3))
    return Body(b["uuid"], origin)


def print_toolgun(excraft: str, name: str, pos=(0, -59, 0), game_dir: str | None = None) -> Body:
    """Spawn a Toolgun blueprint as a physics body with /aerotoolgun print_blueprint (the creative/op path; the
    survival Portable Structure Printer builds the same blueprint from materials)."""
    import os
    import shutil
    from pathlib import Path
    from . import server
    clear_bodies()
    root = Path(game_dir) if game_dir else server.connection_path.parents[1]
    target = root / "enxv_aeronautics_structures" / f"{name}.excraft"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(excraft, target)
    rpc("tick", action="unfreeze")
    command("sable paused false")
    out = command(f"aerotoolgun print_blueprint {name} {pos[0]} {pos[1]} {pos[2]}")
    if not any("Loaded blueprint" in line for line in out):
        raise RuntimeError("Toolgun print failed: " + " ".join(out))
    time.sleep(2.0)
    listed = bodies()
    if len(listed) != 1:
        raise RuntimeError(f"Expected one printed body, found {len(listed)}")
    b = listed[0]
    return Body(b["uuid"], tuple(b["plot_min"]))


def hold(keys: list[int], seconds: float, sample: float = 0.5, body: Body | None = None) -> list[dict]:
    rpc("key", action="press", keys=keys)
    rows = []
    try:
        t0 = time.monotonic()
        while time.monotonic() - t0 < seconds:
            time.sleep(sample)
            if body:
                s = body.state()
                rows.append({"t": round(time.monotonic() - t0, 2), "pos": s["pos"], "heading": s["heading"], "tilt": s["tilt"]})
    finally:
        rpc("key", action="release", keys=keys)
    return rows


def tap(keys: list[int], seconds: float = 0.4):
    rpc("key", action="press", keys=keys)
    time.sleep(seconds)
    rpc("key", action="release", keys=keys)
    time.sleep(0.5)


def summary(rows: list[dict]) -> dict:
    if len(rows) < 2:
        return {}
    a, b = rows[0], rows[-1]
    dt = b["t"] - a["t"]
    dist = math.hypot(b["pos"][0] - a["pos"][0], b["pos"][2] - a["pos"][2])
    return {"speed": round(dist / dt, 2) if dt else 0, "dx": round(b["pos"][0] - a["pos"][0], 2),
            "heading_change": round(b["heading"] - a["heading"], 1), "max_tilt": round(max(r["tilt"] for r in rows), 1)}
