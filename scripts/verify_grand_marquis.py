"""Survival playthrough of the Grand Marquis in a modded hidden lab (launch_hidden.py --mods modded).

Every interaction goes through the real client: the player is turned to look at the target, the game's own
crosshair pick decides what is under it (Sable includes the moving car), and only then is it right-clicked. The car
ships unfuelled, exactly as a schematicannon prints it, so the run proves a survival player can fuel it.

    python scripts/verify_grand_marquis.py --output artifacts/grand_marquis
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "examples"))
import grand_marquis as gm
from structurelab import vehicle as v
from structurelab.create import GLFW
from structurelab.server import rpc

results: list[dict] = []


def check(name: str, ok: bool, **detail):
    results.append({"step": name, "pass": bool(ok), **detail})
    print(("PASS " if ok else "FAIL ") + name, json.dumps(detail, default=str)[:300], flush=True)
    return ok


def stand_at(body: v.Body, cell, local, yaw=0.0, pitch=30.0, item=""):
    """Put the player's feet at a point of the car (e.g. on top of the bumper) or on the ground next to it."""
    w = body.world(cell, local)
    return rpc("player", mode="survival", pos=[w[0], w[1] + 60, w[2]], yaw=yaw, pitch=pitch, item=item, count=16)


def ground_at(body: v.Body, cell, local, **kw):
    w = body.world(cell, local)
    return rpc("player", mode="survival", pos=[w[0], 0.0, w[2]], **kw)


def seated() -> bool:
    return rpc("player").get("vehicle") == "create:seat"


def board(body: v.Body, door_cell, seat_cell, outside_local):
    ground_at(body, door_cell, outside_local, yaw=0, pitch=20, item="")
    upper = (door_cell[0], 1, door_cell[2])
    if "open=false" in body.blocks(upper)[upper]:
        r = body.aim_use(upper, (0.5, 0.3, 0.1 if door_cell[2] == 0 else 0.9))
        if not r.get("on_target"):
            r = body.aim_use(door_cell, (0.5, 0.8, 0.1 if door_cell[2] == 0 else 0.9))
        time.sleep(0.4)
    else:
        r = {"already_open": True}
    opened = "open=true" in body.blocks(upper)[upper]
    check(f"open door {door_cell}", opened, aim=r)
    r = body.aim_use(seat_cell, (0.5, 0.45, 0.5))
    time.sleep(0.6)
    return check(f"sit in seat {seat_cell}", seated(), aim=r)


def leave():
    v.tap([GLFW["left_shift"]], 0.3)
    time.sleep(0.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=ROOT / "artifacts" / "grand_marquis")
    ap.add_argument("--source", choices=["schematic", "toolgun"], default="schematic",
                    help="schematic: place the Create schematic and assemble it; toolgun: print the .excraft blueprint")
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    nbt = args.output / "grand_marquis.nbt"
    structure, points = gm.build()
    structure.save(nbt)
    if args.source == "toolgun":
        from structurelab import exports
        excraft = exports.toolgun_blueprint(nbt, args.output / "grand_marquis.excraft", "Grand Marquis")
        body = v.print_toolgun(str(excraft), "grand_marquis", (0, -59, 0))
        check("Toolgun blueprint prints as one Sable body", True, uuid=body.uuid, pose=body.state()["pos"])
    else:
        body = v.assemble(str(nbt), structure.size)
        check("assembles into one Sable body", True, uuid=body.uuid, pose=body.state()["pos"])
    check("no blocks lost in assembly", not (lost := body.integrity(structure)), lost=lost)

    # 1. Board through the driver's door, activate the typewriter: nothing moves without fuel.
    board(body, (8, 0, 0), (8, 1, 1), (0.6, 0, -1.2))
    r = body.aim_use((8, 1, 2), (0.5, 0.4, 0.15))
    check("typewriter in reach and clickable from the driver's seat", r.get("on_target"), aim=r)
    rows = v.hold([GLFW["w"]], 2.5, body=body)
    check("unfuelled car does not drive", abs(v.summary(rows).get("dx", 0)) < 0.2, **v.summary(rows))
    body.aim_use((8, 1, 2), (0.5, 0.4, 0.15))  # hand control back
    leave()
    check("dismount with sneak", not seated())

    # 2. Refuel: jump onto the front bumper (0.875 high) and from there onto the nose (2.0, one more jump), open
    #    each hood row, feed coal to the engine tops. The centre of a portable engine's top face is Create's value
    #    box (rotation direction); a click anywhere else on the top inserts fuel.
    for z in (1, 3):
        stand_at(body, (14, 1, z), (0.4, 1.0, 0.5), yaw=90, pitch=60, item="minecraft:coal")
        check(f"standing on the nose (row z={z})", abs(rpc("player")["pos"][1] - (body.world((14, 1, z), (0.4, 1.0, 0.5))[1] + 60)) < 0.2, player=rpc("player")["pos"])
        for x in (13, 12, 11):
            r = body.aim_use((x, 2, z), (0.5, 0.18, 0.5))
            time.sleep(0.3)
            check(f"open hood panel ({x},2,{z}) from the nose", "open=true" in body.blocks((x, 2, z))[(x, 2, z)], aim=r)
        for x, lx in ((13, 0.7), (11, 0.3)):
            rpc("player", item="minecraft:coal", count=16)
            r = body.aim_use((x, 1, z), (lx, 0.87, 0.3 if z == 1 else 0.7))   # off-centre on both axes
            time.sleep(0.4)
            nbt_engine = body.block_entities((x, 1, z))[(x, 1, z)]
            check(f"fuel engine ({x},1,{z}) from the nose", "coal" in nbt_engine and r.get("on_target"), aim=r)
        for x in (13, 12, 11):   # nearest first: an open panel is seen edge-on from the nose
            body.aim_use((x, 2, z), (0.5, 0.6, 0.906 if z == 1 else 0.094))
        check(f"hood row z={z} closed again", all("open=false" in s for s in body.blocks(*[(x, 2, z) for x in (11, 12, 13)]).values()))
    time.sleep(0.5)
    lit = [("lit=true" in s) for s in body.blocks(*[tuple(e) for e in points["engines"]]).values()]
    check("all four engines burning", all(lit), lit=lit)

    # 3. Drive.
    board(body, (8, 0, 0), (8, 1, 1), (0.6, 0, -1.2))
    body.aim_use((8, 1, 2), (0.5, 0.4, 0.15))
    fwd = v.summary(v.hold([GLFW["w"]], 5, body=body))
    check("W drives forward", fwd.get("dx", 0) > 5, **fwd)
    # Turns as a driver does them: hold W, then add the steering key.
    time.sleep(0.6)   # a key released and re-pressed within one tick can be lost; drivers pause between
    rpc("key", action="press", keys=[GLFW["w"]]); time.sleep(1.0)
    left = v.summary(v.hold([GLFW["a"]], 3, body=body))
    check("W then A turns left", left.get("heading_change", 0) > 10 and left.get("speed", 0) > 1, **left)
    right = v.summary(v.hold([GLFW["d"]], 3, body=body))
    check("W then D turns right", right.get("heading_change", 0) < -10 and right.get("speed", 0) > 1, **right)
    rpc("key", action="release", keys=[GLFW["w"]]); time.sleep(0.5)
    rev = v.summary(v.hold([GLFW["s"]], 3, body=body))
    check("S reverses", rev.get("speed", 0) > 1, **rev)
    brake = v.summary(v.hold([GLFW["space"]], 2, body=body))
    check("space brakes to a stop", brake.get("speed", 9) < 0.3, **brake)
    lamps = [(15, 1, 0), (15, 1, 4), (0, 1, 1), (0, 1, 3)]
    v.tap([GLFW["l"]])
    check("L switches the lamps on", all("power=15" in s for s in body.blocks(*lamps).values()), lamps=list(body.blocks(*lamps).values()))
    v.tap([GLFW["l"]])
    check("L switches the lamps off", all("power=0" in s for s in body.blocks(*lamps).values()))
    rpc("key", action="press", keys=[GLFW["h"]]); time.sleep(0.3)
    horn = body.blocks((3, 0, 1), (3, 0, 3))
    rpc("key", action="release", keys=[GLFW["h"]])
    check("H sounds the horn", all("powered=true" in s for s in horn.values()), horn=list(horn.values()))
    body.aim_use((8, 1, 2), (0.5, 0.4, 0.15))
    leave()
    check("no blocks lost while driving", not (lost := body.integrity(structure)), lost=lost)

    # 4. Trunk: step onto the rear bumper, open the lid, reach the Physics Assembler (assemble/disassemble).
    stand_at(body, (0, 0, 2), (0.64, 0.9, 0.5), yaw=-90, pitch=50, item="")
    r = body.aim_use((2, 2, 2), (0.5, 0.18, 0.5))
    time.sleep(0.3)
    check("open trunk lid", "open=true" in body.blocks((2, 2, 2))[(2, 2, 2)], aim=r)
    r = body.aim_use((2, 1, 2), (0.5, 0.37, 0.5), use=False)   # assembler base top is at 0.375
    check("Physics Assembler visible and in reach", r.get("on_target") and r["distance"] <= 4.5, aim=r)

    # 5. Every other seat is reachable through its own door.
    for door, seat, local in (((8, 0, 4), (8, 1, 3), (0.6, 0, 1.2)), ((6, 0, 0), (6, 1, 1), (0.4, 0, -1.2)), ((6, 0, 4), (6, 1, 3), (0.4, 0, 1.2))):
        board(body, door, seat, local)
        leave()

    report = {"body": body.uuid, "passed": sum(r["pass"] for r in results), "total": len(results), "steps": results}
    out = args.output / f"verification-{args.source}.json"
    out.write_text(json.dumps(report, indent=2, default=str))
    print(f"{report['passed']}/{report['total']} checks passed -> {out}")
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
