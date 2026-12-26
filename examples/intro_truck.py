"""The intro truck: a boxy off-roader driven by an EvansComputerMod computer with the mod's Xbox controller.

Frame: +X is the front, z=0 is the driver's (left) side, y=0 is the chassis layer; 18 x 6 x 7 cells. See
docs/INTRO_TRUCK.md for how it is staged and driven.

Computer
    The dash is a 3 x 2 HD Screen wall facing the seats. The Terminal sits at its passenger end, touching the wall,
    with a Speaker under it. A Redstone Link Module drives everything below by Create link frequency, and a
    Controller Receiver Module listens to the controller. There is no steering wheel.
Drive train
    A creative motor (256 RPM) feeds a Simulated directional gearshift (the transmission: neither side powered is
    neutral) and one row of chain drives under the floor, whose first and last blocks are the two axles: four-wheel
    drive with every wheel turning the same way.
Steering, brake
    Links beside the front wheel mounts steer in proportion to their strength; links on top of all four mounts brake.
TNT
    A block of TNT behind the front seats around one link receiver on its own frequency.
"""
from __future__ import annotations
import argparse
import json
import sys
import uuid
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from structurelab import Structure
from structurelab import create as c
from structurelab import computer, sculpt

LENGTH, HEIGHT, WIDTH = 18, 6, 7
REAR_AXLE, FRONT_AXLE = 4, 13
MID = 3                                     # centreline column
COMPUTER_ID = uuid.UUID("ec0c0de0-0000-4000-8000-000000000001")
TIRE = "offroad:large_tire"
SUSPENSION = 40

IRON = "minecraft:iron_ingot"
FREQ = {name: (f"minecraft:{first}", IRON) for name, first in {
    "forward": "lime_dye", "reverse": "orange_dye", "left": "light_blue_dye", "right": "magenta_dye",
    "brake": "red_dye", "horn": "yellow_dye", "lights": "white_dye", "tnt": "gunpowder"}.items()}

PAINT, BLACK, GLASS, TRIM, LENS, CHROME = 1, 2, 3, 4, 5, 6
MATERIALS = {PAINT: "minecraft:orange_concrete", BLACK: "minecraft:black_concrete", GLASS: "minecraft:glass",
             TRIM: "minecraft:gray_concrete", LENS: "minecraft:red_concrete", CHROME: "minecraft:iron_block"}

DASH_X = 11
SCREENS = [(DASH_X, y, z) for y in (1, 2) for z in (2, 3, 4)]
TERMINAL, SPEAKER = (DASH_X, 2, 5), (DASH_X, 1, 5)
WINDSCREEN = (DASH_X, 3, 2)                                                 # straight ahead of the driver
SEATS = {"driver": (8, 2, 2), "passenger": (8, 2, 4)}
TNT_LINK = (5, 1, 3)
TNT = [p for p in ((x, y, z) for x in (5, 6) for y in (1, 2) for z in (2, 3, 4)) if p != TNT_LINK]


def mechanics(s: Structure, suspension: int = SUSPENSION, rpm: int = 256):
    for x in (REAR_AXLE, FRONT_AXLE):
        c.wheel_mount(s, (x, 0, 1), "north", TIRE, suspension)
        c.wheel_mount(s, (x, 0, 5), "south", TIRE, suspension)
        for z in (2, 4):
            s.set((x, 0, z), "create:shaft", {"axis": "z"})
        for z in (1, 5):
            c.redstone_link(s, (x, 1, z), "up", FREQ["brake"])
    for x in range(REAR_AXLE, FRONT_AXLE + 1):
        part = "start" if x == REAR_AXLE else "end" if x == FRONT_AXLE else "middle"
        s.set((x, 0, MID), "create:encased_chain_drive", {"axis": "z", "axis_along_first": "true", "part": part})
    s.set((9, 0, 1), "create:creative_motor", {"facing": "south"}, c.be("create:motor", ScrollValue=c.nbt.Int(rpm)))
    s.set((9, 0, 2), "simulated:directional_gearshift",
          {"facing": "east", "axis_along_first": "false", "left_powered": "false", "right_powered": "false"})
    c.redstone_link(s, (10, 0, 2), "east", FREQ["reverse"])
    c.redstone_link(s, (8, 0, 2), "west", FREQ["forward"])
    # A mount steers towards its powered side face; the two mounts face opposite ways.
    for z, d in ((1, -1), (5, +1)):
        c.redstone_link(s, (FRONT_AXLE + d, 0, z), "east" if d > 0 else "west", FREQ["left"])
        c.redstone_link(s, (FRONT_AXLE - d, 0, z), "west" if d > 0 else "east", FREQ["right"])


def fittings(s: Structure):
    for p in SCREENS:
        s.set(p, "evanscomputermod:hd_screen", {"facing": "west"},
              c.be("evanscomputermod:screen_block_entity"))
    computer.fitted_terminal(s, TERMINAL, COMPUTER_ID, facing="west",
                             modules=("redstone_link_module", "controller_receiver_module"))
    s.set(SPEAKER, "evanscomputermod:speaker", {"facing": "west"})
    for y in (1, 2):
        s.set((DASH_X, y, 1), MATERIALS[BLACK])
    for x, y, z in SEATS.values():
        s.set((x, 1, z), MATERIALS[TRIM])
        c.seat(s, (x, y, z), "black")
    # The load: one receiver touches its neighbours, and each blast sets off the rest.
    for p in TNT:
        s.set(p, "minecraft:tnt", {"unstable": False})
    c.redstone_link(s, TNT_LINK, "up", FREQ["tnt"])
    # Horn: two note blocks a third apart in the nose, air above them.
    for z, note in ((2, 6), (4, 10)):
        s.set((15, 1, z), "minecraft:note_block", {"instrument": "harp", "note": note, "powered": False})
    s.set((15, 0, MID), MATERIALS[TRIM])
    c.redstone_link(s, (15, 1, MID), "up", FREQ["horn"])
    # Lamps hang on full blocks that a receiver behind each one powers.
    lamp = lambda value: c.be("bits_n_bobs:headlamp", headlampPlacements=c.nbt.ByteArray([value if i == 4 else 0 for i in range(9)]))
    for z in (1, 5):
        s.set((16, 2, z), MATERIALS[TRIM])
        c.redstone_link(s, (15, 2, z), "west", FREQ["lights"])
        s.set((17, 2, z), "bits_n_bobs:headlamp", {"facing": "east", "forced_on": False, "power": 0}, lamp(1))
        s.set((1, 2, z), MATERIALS[LENS])
        c.redstone_link(s, (2, 2, z), "east", FREQ["lights"])
        s.set((0, 2, z), "bits_n_bobs:headlamp", {"facing": "west", "forced_on": False, "power": 0}, lamp(16))
    door = lambda: c.be("copycats:copycat", Material=c.state(MATERIALS[PAINT]), Item=c.item(MATERIALS[PAINT]), EnableCT=c.nbt.Byte(1))
    for z in (0, 6):
        s.set((8, 0, z), MATERIALS[BLACK])                                    # a door stands on a full block
    for half, y in (("lower", 1), ("upper", 2)):
        s.set((8, y, 0), "copycats:copycat_door", {"facing": "south", "half": half, "hinge": "left", "open": False, "powered": False}, door())
        s.set((8, y, 6), "copycats:copycat_door", {"facing": "north", "half": half, "hinge": "right", "open": False, "powered": False}, door())


def body_field() -> np.ndarray:
    """The shell at 1/8 block. Each cell gets one surface where possible: roof and hood have a layer of their own."""
    R = sculpt.R
    X, Y, Z = np.meshgrid(*((np.arange(n * R) + 0.5) / R for n in (LENGTH, HEIGHT, WIDTH)), indexing="ij")
    dz = np.abs(Z - WIDTH / 2)
    skin = (dz > 3.25) | (X < 1.25)
    tub = (X > 1) & (X < 17) & (Y < 3)
    house = (X > 1) & (X < 12) & (Y > 3) & (Y < 5)
    field = np.zeros(X.shape, np.int8)
    field[tub & (skin | (X > 16.75)) & (Y > 1)] = PAINT
    field[tub & (Y > 1) & (dz > 2.5) & ((X < 2) | (X > 16))] = PAINT          # solid corners
    field[tub & (dz > 3) & (Y > 0.5) & (Y < 1)] = BLACK                        # sills
    field[(X > 12) & (X < 17) & (Y > 3) & (Y < 3.25)] = PAINT                 # hood
    field[(X > 13) & (X < 16) & (Y > 3) & (Y < 3.25) & (dz < 1.5)] = BLACK    # its matt panel
    # Windows all round between body-coloured pillars, under a black roof.
    field[house & (skin | (X > 11.75))] = GLASS
    for a, b in ((1, 1.25), (4, 5), (7, 8), (11.75, 12)):
        field[house & (dz > 3.25) & (X > a) & (X < b)] = PAINT
    field[(X > 1) & (X < 12) & (Y > 5) & (Y < 5.25)] = BLACK
    # Square wheel arches with a black flare.
    for ax in (REAR_AXLE, FRONT_AXLE):
        arch = (X > ax - 1) & (X < ax + 2) & (dz > 2.5)
        field[arch & (Y < 2)] = 0
        field[arch & (Y > 1.75) & (Y < 2)] = BLACK
    # Black grille between the lamps, bumpers and skid plates front and rear.
    field[(X > 16.75) & (X < 17) & (Y > 1) & (Y < 3) & (dz < 1.5)] = BLACK
    field[(Y > 0) & (Y < 1) & (((X > 0.5) & (X < 1)) | ((X > 17) & (X < 17.5)))] = BLACK
    field[(Y > 0.5) & (Y < 1) & (((X > 1) & (X < 2)) | ((X > 16) & (X < 17)))] = BLACK
    return field


def floor(s: Structure):
    for x in range(1, LENGTH - 1):
        for z in range(1, WIDTH - 1):
            if (x, 0, z) not in s.blocks:
                c.copycat(s, (x, 0, z), "copycat_slab", MATERIALS[BLACK], {"axis": "y", "type": "top"})
            if 1 < x < DASH_X and (x, 1, z) not in s.blocks:
                s.set((x, 1, z), "minecraft:black_carpet")


def build(chassis_only=False, suspension=SUSPENSION, rpm=256, library=None) -> tuple[Structure, dict]:
    s = Structure((LENGTH, HEIGHT, WIDTH))
    mechanics(s, suspension, rpm)
    fittings(s)
    floor(s)
    stats = {}
    if not chassis_only:
        reserved = set(s.blocks)
        for ax in (REAR_AXLE, FRONT_AXLE):
            reserved |= {(x, 0, z) for x in (ax - 1, ax, ax + 1) for z in (0, 6)}
        reserved |= {(15, 2, 2), (15, 2, 4)}                                  # air above the horn
        stats = sculpt.compile_field(s, library or sculpt.Library.load(), body_field(), MATERIALS, reserved=reserved,
                                     weights={TRIM: 0.8, CHROME: 2.0})
    c.super_glue(s, (0, 0, 0), (LENGTH - 1, HEIGHT - 1, WIDTH - 1))
    return s, {"computer": str(COMPUTER_ID), "terminal": TERMINAL, "speaker": SPEAKER, "screens": SCREENS, "seats": SEATS,
               "tnt": TNT, "doors": [(8, 1, 0), (8, 1, 6)], "compile": stats}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", required=True, help="Path of the .nbt file to write")
    ap.add_argument("--chassis-only", action="store_true")
    ap.add_argument("--suspension", type=int, default=SUSPENSION)
    args = ap.parse_args()
    structure, points = build(args.chassis_only, args.suspension)
    result = structure.save(args.output)
    Path(args.output).with_suffix(".points.json").write_text(json.dumps(points, indent=2, default=str))
    from structurelab import exports
    exports.toolgun_blueprint(args.output, Path(args.output).with_suffix(".excraft"), Path(args.output).stem)
    print(json.dumps({**result, "blocks": len(structure.blocks), "compile": points["compile"]}, default=str))
