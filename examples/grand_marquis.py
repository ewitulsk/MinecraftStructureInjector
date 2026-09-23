"""1989 Mercury Grand Marquis LS: a drivable Create Aeronautics / Sable physics car, white with a red velvet interior.

Scale about 2.5:1. Frame: +X is the front, z=0 is the driver's (left) side, y=0 is the chassis layer. The body spans
x 1..15; cells x=0 and x=15 hold the tail lamps and headlamps. See docs/GRAND_MARQUIS.md for the probe results
behind every wiring constant.

Drive train (verified in the modded lab)
    Two portable engines (2048 SU each at 32 RPM) meet in a gearbox under the dash. The Simulated directional
    gearshift after it is the transmission: W powers its north side (forward), S its south side (reverse), neither is
    neutral. Two 2x stages (a powered adjustable chain gearshift driving an encased chain drive) raise the speed to
    128 RPM; the second stage's chain drive *is* the rear axle, a straight-through shaft (a Create gearbox would
    reverse one wheel). Two driven wheel mounts at 16 SU/RPM load exactly the 4096 SU the engines supply.
Steering
    Offroad wheel mounts steer toward the side face that receives redstone. A / D power receivers on the front
    mounts' faces: left = back face of the driver-side mount and front face of the passenger-side mount.
Brake, horn, lights
    Space powers receivers on top of all four mounts. H sounds two note blocks in the trunk (a dual-tone horn).
    L pulses a powered toggle latch that keys a transmitter; receivers behind the headlamps and tail lamps light
    them through solid conducting body blocks.
Survival access
    Front and rear doors open; the side-hinged hood panels open onto all four engines' fuel slots (step onto the
    front bumper: at this scale the lids sit above standing eye height); the trunk lid opens
    onto the Physics Assembler (hold and drag to assemble or disassemble the car). The typewriter is in reach of the
    driver's seat.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from structurelab import Structure
from structurelab import create as c
from structurelab import sculpt

LENGTH, HEIGHT, WIDTH = 16, 5, 5
REAR_AXLE, FRONT_AXLE = 5, 12
Y = 0

FREQ = {
    "forward": ("minecraft:lime_dye", "minecraft:iron_ingot"),
    "reverse": ("minecraft:orange_dye", "minecraft:iron_ingot"),
    "left": ("minecraft:light_blue_dye", "minecraft:iron_ingot"),
    "right": ("minecraft:magenta_dye", "minecraft:iron_ingot"),
    "brake": ("minecraft:red_dye", "minecraft:iron_ingot"),
    "horn": ("minecraft:yellow_dye", "minecraft:iron_ingot"),
    "lights": ("minecraft:white_dye", "minecraft:iron_ingot"),
    "lights_on": ("minecraft:white_dye", "minecraft:gold_ingot"),
}
KEYS = {"w": "forward", "s": "reverse", "a": "left", "d": "right", "space": "brake", "h": "horn", "l": "lights"}

WIRING = {
    "forward_side": "south",
    "steer_left_dx": {1: -1, 3: +1},
    "suspension": 40,
    "tire": "offroad:tire",
    # Engines facing each other on the shared chain must be authored with opposite rotation settings. Left equal,
    # the game flips whichever engine starts second to match the first, so the car's forward direction would depend
    # on the order a player fuels the engines.
    "reverse_east": True,
    "reverse_west": False,
}

PAINT, CHROME, GLASS, VELVET, BLACK, LENS, GRILLE = 1, 2, 3, 4, 5, 6, 7
MATERIALS = {PAINT: "minecraft:white_concrete", CHROME: "minecraft:iron_block", GLASS: "minecraft:gray_stained_glass",
             VELVET: "minecraft:red_wool", BLACK: "minecraft:black_concrete", LENS: "minecraft:red_stained_glass",
             GRILLE: "minecraft:light_gray_concrete"}


# ------------------------------------------------------------------ mechanics

def mechanics(s: Structure, wiring: dict = WIRING, fuelled: bool = False) -> dict:
    """Four engines -> 2x -> transmission -> 2x -> 2x = 256 RPM at the rear wheels (Create's speed limit).

    Two driven mounts load 16 SU/RPM each: 8192 SU at 256 RPM, exactly four portable engines. Top speed is set by
    wheel RPM over body mass (about 4 blocks/s per 256 RPM at 120 mass), not by tire size.
    """
    tire = wiring["tire"]
    fx, rx = FRONT_AXLE, REAR_AXLE
    for x in (rx, fx):
        c.wheel_mount(s, (x, Y, 1), "north", tire, wiring["suspension"])
        c.wheel_mount(s, (x, Y, 3), "south", tire, wiring["suspension"])
    # Engine bay (y=1): a three-drive chain across the car combines four engines, two from each end.
    bx = fx
    for z, part in ((1, "start"), (2, "middle"), (3, "end")):
        s.set((bx, Y + 1, z), "create:encased_chain_drive", {"axis": "x", "axis_along_first": "false", "part": part})
    engines = []
    for z in (1, 3):
        for ex, facing in ((bx - 1, "east"), (bx + 1, "west")):
            c.portable_engine(s, (ex, Y + 1, z), facing, "white", infinite=fuelled, reverse=wiring["reverse_" + facing])
            engines.append((ex, Y + 1, z))
    # Stage 0: the chain's middle drive feeds a powered gearshift that drops 2x into the tunnel (vertical chain).
    s.set((bx - 1, Y + 1, 2), "create:adjustable_chain_gearshift", {"axis": "x", "axis_along_first": "true", "part": "end", "powered": "true"})
    s.set((bx - 1, Y, 2), "create:encased_chain_drive", {"axis": "x", "axis_along_first": "true", "part": "start"})
    s.set((bx - 2, Y + 1, 2), "minecraft:redstone_block")        # holds stage 0 (inside the dash)
    s.set((bx - 2, Y, 2), "create:shaft", {"axis": "x"})
    gx = fx - 3                                                    # transmission: directional gearshift
    s.set((gx, Y, 2), "simulated:directional_gearshift",
          {"facing": "north", "axis_along_first": "true", "left_powered": "false", "right_powered": "false"})
    fwd, rev = (1, 3) if wiring["forward_side"] == "north" else (3, 1)
    c.redstone_link(s, (gx, Y, fwd), "north" if fwd == 1 else "south", FREQ["forward"])
    c.redstone_link(s, (gx, Y, rev), "north" if rev == 1 else "south", FREQ["reverse"])
    sx = gx - 1                                                    # stage 1 (under the front seats)
    s.set((sx, Y, 2), "create:adjustable_chain_gearshift", {"axis": "x", "axis_along_first": "false", "part": "end", "powered": "true"})
    s.set((sx, Y, 1), "create:encased_chain_drive", {"axis": "x", "axis_along_first": "false", "part": "start"})
    s.set((sx - 1, Y, 2), "minecraft:redstone_block")              # holds stages 1 and 2
    for x in range(rx + 2, sx):
        s.set((x, Y, 1), "create:shaft", {"axis": "x"})
    s.set((rx + 1, Y, 1), "create:gearbox", {"axis": "y"})
    s.set((rx, Y, 2), "create:encased_chain_drive", {"axis": "z", "axis_along_first": "true", "part": "start"})   # rear axle
    s.set((rx + 1, Y, 2), "create:adjustable_chain_gearshift", {"axis": "z", "axis_along_first": "true", "part": "end", "powered": "true"})
    assert sx - 1 == rx + 2, "the shared redstone block must touch both stage gearshifts"
    for z, d in wiring["steer_left_dx"].items():
        c.redstone_link(s, (fx + d, Y, z), "east" if d > 0 else "west", FREQ["left"])
        c.redstone_link(s, (fx - d, Y, z), "east" if -d > 0 else "west", FREQ["right"])
    for z in (1, 3):
        c.redstone_link(s, (rx, Y + 1, z), "up", FREQ["brake"])   # rear brakes (the front mounts carry the engine chain)
    return {"engines": engines, "transmission": (gx, Y, 2)}


def accessories(s: Structure) -> dict:
    """Horn, lights, controls, seats, doors, hood, trunk, assembler, lamps. Returns interaction points."""
    rx, fx = REAR_AXLE, FRONT_AXLE
    # Horn: two note blocks (a third apart) in the trunk floor with air above them; receiver between.
    for z in (1, 2, 3):
        s.set((2, Y, z), MATERIALS[PAINT])
        s.set((4, Y, z), MATERIALS[PAINT])
    s.set((3, Y, 1), "minecraft:note_block", {"instrument": "harp", "note": 6, "powered": False})
    s.set((3, Y, 3), "minecraft:note_block", {"instrument": "harp", "note": 10, "powered": False})
    c.redstone_link(s, (3, Y, 2), "east", FREQ["horn"])
    # Lights: L receiver -> powered toggle latch -> transmitter (lights_on), on full blocks (a diode breaks without
    # one under it). No lights_on receiver may touch the transmitter, or it would hold itself on. The rear brake
    # receiver beside the transmitter also keys it while braking, which doubles as brake lights.
    # The L receiver strongly powers the block it stands on, which touches the rear mount's steering face:
    # stand it on glass (holds a link, conducts no redstone).
    s.set((4, Y, 1), "minecraft:white_stained_glass")
    c.redstone_link(s, (4, Y + 1, 1), "up", FREQ["lights"])
    s.set((4, Y + 1, 2), "create:powered_toggle_latch", {"facing": "north", "powered": False, "powering": False})
    c.redstone_link(s, (4, Y + 1, 3), "up", FREQ["lights_on"], receiver=False)
    for z in (1, 3):
        c.redstone_link(s, (2, Y + 1, z), "east", FREQ["lights_on"])       # tail lamps via the x=1 blocks
    for z in (0, 4):
        c.redstone_link(s, (fx + 2, Y, z), "down", FREQ["lights_on"])      # headlamps: hang under the x=14 corner blocks
        s.set((fx + 2, Y + 1, z), "minecraft:white_concrete")
    for z in (1, 3):
        s.set((1, Y + 1, z), "minecraft:red_concrete")
    # Lamps: bits_n_bobs headlamps, 9 slots per cell; value 1 = plain, dye id + 2 = dyed (red = 16).
    lamp = lambda value, slots: c.be("bits_n_bobs:headlamp", headlampPlacements=c.nbt.ByteArray([value if i in slots else 0 for i in range(9)]))
    for z in (0, 4):
        s.set((LENGTH - 1, Y + 1, z), "bits_n_bobs:headlamp", {"facing": "east", "forced_on": False, "power": 0}, lamp(1, {6, 7, 8}))
    for z in (1, 3):
        s.set((0, Y + 1, z), "bits_n_bobs:headlamp", {"facing": "west", "forced_on": False, "power": 0}, lamp(16, {6, 7, 8}))
    # Controls and seats: front bench (driver, passenger), rear bench of three.
    c.linked_typewriter(s, (8, 1, 2), "west", {k: FREQ[v] for k, v in KEYS.items()})
    for p in ((8, 1, 1), (8, 1, 3), (6, 1, 1), (6, 1, 2), (6, 1, 3)):
        c.seat(s, p, "red")
    # Steering wheel on the dash top, leaving the footwells open: the front engines are fuelled through them.
    s.set((10, 2, 1), "simulated:steering_wheel", {"facing": "west", "on_floor": False, "waterlogged": False},
          c.be("simulated:steering_wheel", Material=c.state("minecraft:dark_oak_planks"), ScrollValue=c.nbt.Int(180)))
    for p in ((9, 1, 1), (7, 1, 1), (7, 1, 2), (7, 1, 3), (9, 1, 2)):
        s.set(p, "minecraft:red_carpet")
    # Doors (copycat, white): closed panels sit on the outer skin; hinges at the front edge, like the real car.
    door = lambda: c.be("copycats:copycat", Material=c.state(MATERIALS[PAINT]), Item=c.item(MATERIALS[PAINT]), EnableCT=c.nbt.Byte(1))
    for x in (6, 8):
        for half, y in (("lower", 0), ("upper", 1)):
            s.set((x, y, 0), "copycats:copycat_door", {"facing": "south", "half": half, "hinge": "left", "open": False, "powered": False}, door())
            s.set((x, y, 4), "copycats:copycat_door", {"facing": "north", "half": half, "hinge": "right", "open": False, "powered": False}, door())
    # Hood and trunk lid (y=2, bottom half): copycat trapdoors.
    # Only cells with nothing powered below them: receivers weak-power the block above, which would open a lid.
    # Lids hinge along the car (an open panel stands on the edge of its cell nearest the centreline) so opened
    # panels never block the view along the car from a bumper to the engines or the assembler.
    side = lambda z: "north" if z <= 2 else "south"   # open panel on the inner edge (towards the centreline)
    for x, z in ((x, z) for x in (fx - 1, fx, fx + 1) for z in (1, 2, 3)):
        s.set((x, 2, z), "copycats:copycat_trapdoor", {"facing": side(z), "half": "bottom", "open": False, "powered": False, "waterlogged": False}, door())
    for x, z in ((2, 2), (3, 1), (3, 2), (3, 3), (4, 2), (4, 3)):   # not over the lamp/lights receivers
        s.set((x, 2, z), "copycats:copycat_trapdoor", {"facing": side(z), "half": "bottom", "open": False, "powered": False, "waterlogged": False}, door())
    c.physics_assembler(s, (2, 1, 2), "east")
    return {"typewriter": (8, 1, 2), "driver_seat": (8, 1, 1), "passenger_seat": (8, 1, 3),
            "rear_seats": [(6, 1, 1), (6, 1, 2), (6, 1, 3)], "hood": [(x, 2, z) for x in (fx - 1, fx + 1) for z in (1, 3)], "trunk": [(2, 2, 2), (3, 2, 2), (4, 2, 2)],
            "assembler": (2, 1, 2), "doors": [(8, 0, 0), (6, 0, 0), (8, 0, 4), (6, 0, 4)]}


# ------------------------------------------------------------------ body

def lerp(a, b, t):
    return a + (b - a) * np.clip(t, 0, 1)


def body_field() -> np.ndarray:
    """Material field at 1/8 block for the body shell (0 = air), in structure block units.

    Copycats can only anchor a shape to a cell face, so every surface lies on a cell boundary: the beltline at
    y=2, hood and trunk lids 2/8 thick on top of it, a 2/8 roof on top of y=3, 2/8 side walls on the outer faces.
    """
    R = sculpt.R
    nx, ny, nz = LENGTH * R, HEIGHT * R, WIDTH * R
    X, Yv, Z = np.meshgrid((np.arange(nx) + 0.5) / R, (np.arange(ny) + 0.5) / R, (np.arange(nz) + 0.5) / R, indexing="ij")
    dz = np.abs(Z - 2.5)
    wall = 0.25
    # Side profile (top of the body): long flat trunk, formal steep backlight, flat roof, raked windshield, long hood.
    top = np.select(
        [X < 2.0, X < 5.0, X < 6.0, X < 9.75, X < 11.25, X < 14.0],
        [np.full_like(X, 2.0), np.full_like(X, 2.25), lerp(2.25, 3.25, (X - 5.0) / 1.0), np.full_like(X, 3.25),
         lerp(3.25, 2.25, (X - 9.75) / 1.5), np.full_like(X, 2.25)],
        np.full_like(X, 2.0))   # nose and tail lips at the fender line: clear sight into the bay and trunk
    half = np.full_like(X, 2.5)
    half = np.where(X > 14.5, 2.5 - (X - 14.5) * 0.5, half)          # softened front corners
    half = np.where(X < 1.5, 2.5 - (1.5 - X) * 0.25, half)            # squarer rear corners
    half = np.where(Yv > 3.0, half - 0.125, half)                     # roof edges tucked in over the glass
    bottom = np.where((X < 1.75) | (X > 14.25), 0.375, 0.125)
    nose = 15.0 - np.clip(Yv - 1.0, 0, None) * 0.25                  # grille and headlamp face rake back
    solid = (X >= 1.0) & (X <= nose) & (Yv >= bottom) & (Yv <= top) & (dz <= half)
    for ax in (REAR_AXLE + 0.5, FRONT_AXLE + 0.5):                    # open wheel arches
        solid &= ~(((X - ax) ** 2 + (Yv - 0.5) ** 2 <= 1.15 ** 2) & (dz >= 1.5))
    field = np.where(solid, PAINT, 0).astype(np.int8)
    inside = (dz <= half - wall) & (Yv >= 1.0)
    cabin = inside & (X > 5.25) & (X < 11.0) & (Yv < top - wall)
    trunk = inside & (X > 1.25) & (X < 5.0) & (Yv < 2.0) & (dz < 1.5)
    bay = inside & (X > 11.0) & (X < 14.0) & (Yv < 2.0) & (dz < 1.5)
    field[cabin | trunk | bay] = 0
    shell = field > 0
    # Greenhouse glass: side windows (C-pillar stays white, thin B-pillar), windshield and backlight.
    side = shell & (dz > half - wall) & (Yv > 2.0) & (Yv < 3.0)
    field[side & (((X > 6.0) & (X < 7.9)) | ((X > 8.1) & (X < 10.5)))] = GLASS
    # Windshield and backlight are solid glass wedges down to the dash / parcel shelf: copycat slopes represent a
    # wedge exactly, while a thin slanted pane has no copycat equivalent.
    field[(X > 9.75) & (X < 11.25) & (Yv > 2.0) & (Yv <= top) & (dz < half - wall)] = GLASS
    field[(X > 5.0) & (X < 6.0) & (Yv > 2.0) & (Yv <= top) & (dz < half - wall)] = GLASS
    # Chrome: chunky bumpers across both ends, a waterfall grille; red lens band across the tail.
    field[solid & ((X < 1.5) | (X > 14.5)) & (Yv > 0.125) & (Yv < 0.875)] = CHROME
    # The bumpers stand half a block proud of the body: a survival player jumps onto them to reach under the
    # hood and trunk lids (at 2.5:1 the lids sit above standing eye height).
    bumper = (dz < 2.4) & (Yv > 0.125) & (Yv < 0.875) & (((X > 0.5) & (X < 1.0)) | ((X > 15.0) & (X < 15.5)))
    field[bumper] = CHROME
    # Waterfall grille between the headlamps: chrome and black vertical bars on a half-block pitch (a copycat byte
    # carries two materials across a cell).
    grille = shell & (X > 14.5) & (Yv > 1.0) & (Yv < 2.0) & (dz < 1.5)
    field[grille] = np.where(np.floor(Z * 2) % 2 == 0, CHROME, BLACK)[grille]
    field[shell & (X < 1.5) & (Yv > 1.0) & (Yv < 2.0)] = LENS
    # Interior-only velvet: dash top under the windshield, parcel shelf, rear seat back, front seat backrests.
    # (Kept to the inner cells z=1..3 so no lining ever shares a cell with the exterior skin.)
    inner = dz < 1.5
    field[(X > 10.5) & (X < 11.0) & (Yv > 1.0) & (Yv < 2.0) & inner & (np.abs(Z - 2.5) < 0.5)] = VELVET  # centre stack
    field[(X > 5.0) & (X < 5.5) & (Yv > 1.0) & (Yv < 2.5) & inner] = VELVET
    field[(X > 7.75) & (X < 8.0) & (Yv > 1.0) & (Yv < 2.5) & inner & (dz > 0.5)] = VELVET
    return field


def reserved_cells(s: Structure) -> set:
    """Cells the compiler must not touch: every placed mechanical/accessory block and the tire and lamp spaces."""
    cells = set(s.blocks)
    for x in (REAR_AXLE - 1, REAR_AXLE, REAR_AXLE + 1, FRONT_AXLE - 1, FRONT_AXLE, FRONT_AXLE + 1):
        for z in (0, 4):
            cells.add((x, 0, z))           # tire space (the wheel well)
    for p in ((3, 1, 1), (3, 1, 3), (10, 1, 1), (10, 1, 3)):
        cells.add(p)                       # air above the horn note blocks; open footwells to the front engines
    return cells


def floor(s: Structure):
    """Cabin and trunk floor cells between the mechanics: white underside, red carpet on top in the cabin."""
    for x in range(1, LENGTH - 1):
        for z in range(1, 4):
            if (x, 0, z) in s.blocks:
                continue
            # Half-height floor keeps the body light (top speed goes as RPM / mass).
            c.copycat(s, (x, 0, z), "copycat_slab", MATERIALS[VELVET] if 5 < x < 11 else MATERIALS[PAINT], {"axis": "y", "type": "bottom"})


def build(chassis_only: bool = False, fuelled: bool = False, wiring: dict = WIRING, library=None) -> tuple[Structure, dict]:
    s = Structure((LENGTH, HEIGHT, WIDTH))
    points = mechanics(s, wiring, fuelled)
    points.update(accessories(s))
    floor(s)
    stats = {}
    if not chassis_only:
        lib = library or sculpt.Library.load()
        stats = sculpt.compile_field(s, lib, body_field(), MATERIALS, reserved=reserved_cells(s), weights={VELVET: 0.3, CHROME: 2.0, LENS: 1.5})
    c.super_glue(s, (0, 0, 0), (LENGTH - 1, HEIGHT - 1, WIDTH - 1))
    points["compile"] = stats
    return s, points


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True, help="Path of the .nbt file to write")
    ap.add_argument("--chassis-only", action="store_true")
    ap.add_argument("--fuelled", action="store_true", help="Infinite engine fuel (lab tests only)")
    args = ap.parse_args()
    structure, points = build(args.chassis_only, args.fuelled)
    result = structure.save(args.output)
    Path(args.output).with_suffix(".points.json").write_text(json.dumps(points, indent=2, default=str))
    print(json.dumps({**result, "blocks": len(structure.blocks), "compile": points["compile"]}, default=str))
