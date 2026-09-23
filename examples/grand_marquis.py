"""1989 Mercury Grand Marquis: a drivable Create Aeronautics / Sable physics car.

Frame: +X is the front of the car, z=0 is the driver's (left) side, y=0 is the chassis layer. The mechanical core is
separate from the body so it can be probed on its own (`--chassis-only`).

Drive train
    portable engine (engine bay, facing -X) -> shaft along the transmission tunnel (z=2) -> directional gearshift
    (W powers one side = forward, S the other = reverse, neither = neutral) -> shaft -> rear axle gearbox ->
    both rear wheel mounts (rear-wheel drive, like the real car).
Steering
    A / D power redstone-link receivers against the side faces of the two front wheel mounts; Offroad wheel
    mounts steer toward the powered side.
Brake / horn / lights
    Space powers receivers on top of all four wheel mounts. H sounds two note blocks (a dual-tone horn).
    L pulses a powered toggle latch that switches the headlamps and tail lamps.

Controls are a Simulated linked typewriter on the centre console, in reach of the driver's seat.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from structurelab import Structure
from structurelab import create as c

LENGTH, WIDTH, HEIGHT = 14, 5, 5
REAR_AXLE, FRONT_AXLE = 4, 11
Y = 0  # chassis layer

# Frequency pairs (two Create frequency items each). One pair per control signal.
FREQ = {
    "forward": ("minecraft:lime_dye", "minecraft:iron_ingot"),
    "reverse": ("minecraft:orange_dye", "minecraft:iron_ingot"),
    "left": ("minecraft:light_blue_dye", "minecraft:iron_ingot"),
    "right": ("minecraft:magenta_dye", "minecraft:iron_ingot"),
    "brake": ("minecraft:red_dye", "minecraft:iron_ingot"),
    "horn": ("minecraft:yellow_dye", "minecraft:iron_ingot"),
    "lights": ("minecraft:white_dye", "minecraft:iron_ingot"),
}
KEYS = {"w": "forward", "s": "reverse", "a": "left", "d": "right", "space": "brake", "h": "horn", "l": "lights"}

# Probe-derived wiring (see docs/GRAND_MARQUIS.md, "Probes"). Which gearshift side is forward, and which side
# face of each front mount steers left, are properties of the mods and are confirmed in the live lab.
WIRING = {
    "gearshift_facing": "north",
    "forward_side": "north",    # receiver beside the gearshift at z-1 (north) or z+1 (south)
    # For each front mount (z), the X offset (+1 front face / -1 back face) of the receiver that steers LEFT.
    "steer_left_dx": {1: -1, 3: +1},
    "suspension": 40,
    "tire": "offroad:tire",
}


def mechanics(s: Structure, wiring: dict = WIRING, fuelled: bool = False):
    """Place the drive train, steering and brake receivers. Returns named interaction points.

    Power: two portable engines (2 x 2048 SU at 32 RPM) meet in a gearbox under the dash. Two 2x stages (a
    powered adjustable chain gearshift driving an encased chain drive) raise that to 128 RPM at the rear wheels;
    two wheel mounts load 16 SU/RPM each, 4096 SU at 128 RPM. The second stage's chain drive *is* the rear axle:
    a straight-through shaft, so both wheels turn together (a Create gearbox would reverse one of them).
    Chain parts: the lower coordinate is `start`; an x-axis chain along z has axis_along_first=false.
    """
    tire = wiring["tire"]
    for x in (REAR_AXLE, FRONT_AXLE):
        c.wheel_mount(s, (x, Y, 1), "north", tire, wiring["suspension"])
        c.wheel_mount(s, (x, Y, 3), "south", tire, wiring["suspension"])
    fx, rx = FRONT_AXLE, REAR_AXLE
    # Engines: E1 in the bay behind the front axle, E2 under the passenger side of the dash.
    c.portable_engine(s, (fx - 1, Y, 2), "west", "white", infinite=fuelled)
    c.portable_engine(s, (fx - 2, Y, 3), "north", "white", infinite=fuelled)
    s.set((fx - 2, Y, 2), "create:gearbox", {"axis": "y"})
    # Stage 1 (under the dash): gearshift at z=2 takes the gearbox output, chain drive at z=1 runs at 2x.
    sx = fx - 3
    s.set((sx, Y, 2), "create:adjustable_chain_gearshift", {"axis": "x", "axis_along_first": "false", "part": "end", "powered": "true"})
    s.set((sx, Y, 1), "create:encased_chain_drive", {"axis": "x", "axis_along_first": "false", "part": "start"})
    s.set((sx, Y + 1, 2), "minecraft:redstone_block")   # holds stage 1 at 2x (inside the centre console)
    # Forward / neutral / reverse, then back along the driver's side of the tunnel to the rear axle.
    dx = sx - 1
    s.set((dx, Y, 1), "simulated:directional_gearshift",
          {"facing": "north", "axis_along_first": "true", "left_powered": "false", "right_powered": "false"})
    fwd_z, rev_z = (0, 2) if wiring["forward_side"] == "north" else (2, 0)
    c.redstone_link(s, (dx, Y, fwd_z), "north" if fwd_z == 0 else "south", FREQ["forward"])
    c.redstone_link(s, (dx, Y, rev_z), "north" if rev_z == 0 else "south", FREQ["reverse"])
    for x in range(rx + 2, dx):
        s.set((x, Y, 1), "create:shaft", {"axis": "x"})
    s.set((rx + 1, Y, 1), "create:gearbox", {"axis": "y"})
    # Stage 2 = rear axle: the gearshift (x=rx+1) drives the axle chain drive (x=rx) at 2x.
    s.set((rx, Y, 2), "create:encased_chain_drive", {"axis": "z", "axis_along_first": "true", "part": "start"})
    s.set((rx + 1, Y, 2), "create:adjustable_chain_gearshift", {"axis": "z", "axis_along_first": "true", "part": "end", "powered": "true"})
    s.set((rx + 1, Y + 1, 2), "minecraft:redstone_block")  # holds stage 2 at 2x (under the rear armrest)
    # Steering receivers on the front mounts' side faces (attached to the mount, facing away from it).
    for z, sdx in wiring["steer_left_dx"].items():
        c.redstone_link(s, (fx + sdx, Y, z), "east" if sdx > 0 else "west", FREQ["left"])
        c.redstone_link(s, (fx - sdx, Y, z), "east" if -sdx > 0 else "west", FREQ["right"])
    # Brakes: receivers on top of every mount.
    for x in (rx, fx):
        for z in (1, 3):
            c.redstone_link(s, (x, Y + 1, z), "up", FREQ["brake"])
    return {"engines": [(fx - 1, Y, 2), (fx - 2, Y, 3)], "gearshift": (dx, Y, 1)}


def controls(s: Structure, typewriter=(7, 1, 2), seats=((7, 1, 1), (7, 1, 3))):
    c.linked_typewriter(s, typewriter, "west", {k: FREQ[v] for k, v in KEYS.items()})
    for p in seats:
        c.seat(s, p, "red")
    return {"typewriter": typewriter, "driver_seat": seats[0], "passenger_seat": seats[1]}


def build(chassis_only: bool = False, fuelled: bool = False, wiring: dict = WIRING) -> tuple[Structure, dict]:
    s = Structure((LENGTH, HEIGHT, WIDTH))
    points = mechanics(s, wiring, fuelled)
    # A bare chassis still needs a floor to carry the seats and console.
    for x in range(1, LENGTH - 1):
        for z in range(WIDTH):
            if (x, Y, z) not in s.blocks and z in (0, 4):
                s.set((x, Y, z), "minecraft:white_concrete")
    for x in range(5, 10):
        for z in (1, 3):
            if (x, Y, z) not in s.blocks:
                s.set((x, Y, z), "minecraft:white_concrete")
    points.update(controls(s))
    c.physics_assembler(s, (1, 1, 2), "east")
    for z in (1, 2, 3):
        s.set((1, 0, z), "minecraft:white_concrete")
    points["assembler"] = (1, 1, 2)
    c.super_glue(s, (0, 0, 0), (LENGTH - 1, HEIGHT - 1, WIDTH - 1))
    return s, points


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True, help="Path of the .nbt file to write")
    ap.add_argument("--chassis-only", action="store_true")
    ap.add_argument("--fuelled", action="store_true", help="Infinite engine fuel (lab tests only)")
    ap.add_argument("--wiring", help="JSON overrides for WIRING")
    args = ap.parse_args()
    wiring = dict(WIRING)
    if args.wiring:
        overrides = json.loads(args.wiring)
        if "steer_left_dx" in overrides:
            overrides["steer_left_dx"] = {int(k): v for k, v in overrides["steer_left_dx"].items()}
        wiring.update(overrides)
    structure, points = build(args.chassis_only, args.fuelled, wiring)
    result = structure.save(args.output)
    Path(args.output).with_suffix(".points.json").write_text(json.dumps(points, indent=2))
    print(json.dumps(result))
