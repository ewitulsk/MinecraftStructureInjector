"""Salt Creek Townhomes — 2730 N 1st St, Lincoln, NE 68521. One block per metre.

Footprint traced from OpenStreetMap way 1381838986 (32.8 x 15.7 m sawtooth row).
Five townhome units over full basements, hip roof with four south-facing
cross-gable bays, garage-door recesses under shed canopies, a covered center
porch, and two rear gabled balcony bumps. Facade and interiors follow the
Brevitas listing photography (51 photos) and the published 4BR/2BA floor plan.

Building-local frame: bx 0-33 west->east, bz 0-16 north->south.
Structure coords: X = bx + 11, Z = bz + 6. North is -Z.
Grade (lawn/pavement top) is y3; slabs at y0 (basement), y4 (F1), y9 (F2),
y14 (attic / eave spring).
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import nbtlib as nbt
from structurelab import Structure

SX, SY, SZ = 56, 23, 40
BX, BZ = 11, 6

Y_B, Y_F1, Y_F2, Y_AT = 0, 4, 9, 14
GRADE = 3

SIDING = "birch_planks"
TRIM = "smooth_quartz"
WAINSCOT = "end_stone_bricks"
ROOF = "brown_terracotta"
RIDGE = "spruce_planks"
WINDOW = "gray_stained_glass_pane"
FAN = "white_stained_glass"
DOOR = "iron_door"
GDOOR = "quartz_pillar"
IWALL = "white_concrete"
PWALL = "white_concrete"
BWALL = "light_gray_concrete"
BFLOOR = "smooth_stone"
LVP = "spruce_planks"
CARPET = "light_gray_carpet"
TILE = "quartz_block"
GFLOOR = "smooth_stone"
LOT = "gray_concrete"
WALK = "smooth_stone"
STRIPE = "white_concrete"
DECK = "spruce_planks"
RAIL = "spruce_fence"
COUNTER = "white_concrete"
CTOP = "smooth_quartz_slab"

# south wall plane (bz) per building-local x column
SOUTH = {}
for a, b, z in ((0, 1, 12), (2, 5, 16), (6, 11, 14), (12, 14, 16), (15, 17, 12),
               (18, 21, 16), (22, 27, 14), (28, 31, 16), (32, 33, 12)):
    for x in range(a, b + 1):
        SOUTH[x] = z
# north wall plane: balcony bumps project to bz0, else main wall at bz2
NORTH = {x: 0 for x in list(range(5, 11)) + list(range(22, 27))}
BUMP1 = (5, 10)
BUMP2 = (22, 26)
PARTY = (8, 15, 21, 27)
BAYS = ((2, 5), (12, 14), (18, 21), (28, 31))          # south gabled bays


class SaltCreek:
    def __init__(self, revision=1):
        self.revision = revision
        self.s = Structure((SX, SY, SZ))
        self.rooms = {}

    # ---- helpers ---------------------------------------------------------
    def b(self, bx, y, bz, block, props=None):
        self.s.set((bx + BX, y, bz + BZ), block, props)

    def sb(self, x, y, z, block, props=None):
        self.s.set((x, y, z), block, props)

    def f(self, bx0, y0, bz0, bx1, y1, bz1, block, props=None):
        if bx0 <= bx1 and y0 <= y1 and bz0 <= bz1:
            self.s.fill((bx0 + BX, y0, bz0 + BZ), (bx1 + BX, y1, bz1 + BZ), block, props)

    def sf(self, x0, y0, z0, x1, y1, z1, block, props=None):
        if x0 <= x1 and y0 <= y1 and z0 <= z1:
            self.s.fill((x0, y0, z0), (x1, y1, z1), block, props)

    def footprint(self, bx, bz):
        return 0 <= bx <= 33 and NORTH.get(bx, 2) <= bz <= SOUTH.get(bx, 12)

    def is_wall(self, bx, bz):
        return self.footprint(bx, bz) and any(
            not self.footprint(bx + dx, bz + dz)
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))

    def win(self, bx, bz, y, w=1, h=2):
        """White-framed window punched in a wall plane; h counts upward."""
        for i in range(w):
            self.f(bx + i, y, bz, bx + i, y + h - 1, bz, WINDOW)
            self.b(bx + i, y - 1, bz, TRIM)
            self.b(bx + i, y + h, bz, TRIM)
        for jamb in (bx - 1, bx + w):
            if self.is_wall(jamb, bz):
                self.f(jamb, y, bz, jamb, y + h - 1, bz, TRIM)

    def door(self, bx, bz, y=None, facing="south"):
        y = Y_F1 if y is None else y
        p = {"facing": facing, "hinge": "left", "open": "true", "powered": "false"}
        self.b(bx, y + 1, bz, DOOR, {**p, "half": "lower"})
        self.b(bx, y + 2, bz, DOOR, {**p, "half": "upper"})
        self.b(bx, y + 3, bz, FAN)                              # transom light

    def slider(self, bx, bz, y, w=2):
        self.f(bx, y + 1, bz, bx + w - 1, y + 2, bz, "glass")
        self.f(bx, y + 3, bz, bx + w - 1, y + 3, bz, TRIM)

    def gdoor(self, bx0, bx1, bz):
        for bx in range(bx0, bx1 + 1):
            self.f(bx, Y_F1 + 1, bz, bx, Y_F1 + 2, bz, GDOOR, {"axis": "x"})
            self.b(bx, Y_F1 + 3, bz, TRIM)

    def shed(self, bx0, bx1, bz0, bz1, y):
        """Shingle shed canopy sloping down toward the lot (south)."""
        rows = bz1 - bz0 + 1
        for i, bz in enumerate(range(bz0, bz1 + 1)):
            self.f(bx0, y - i * 2 // rows, bz, bx1, y - i * 2 // rows, bz, ROOF)
        self.f(bx0, y - 1, bz1, bx1, y - 1, bz1, TRIM)            # fascia
        for bx in (bx0, bx1):                                     # corner posts
            self.f(bx, Y_F1 + 1, bz1, bx, y - 1, bz1, TRIM)

    def open_door(self, bx, bz, y):
        self.f(bx, y + 1, bz, bx, y + 2, bz, "air")

    def stair_up(self, bx, bz0, direction=-1, width=1):
        """Straight run, feet y5 -> F2 slab top y10. direction -1 climbs north."""
        facing = "north" if direction < 0 else "south"
        for i in range(5):
            bz = bz0 + i * direction
            # clear everything above this step so wall remnants can't scalp the climber
            self.f(bx, Y_F1 + 2 + i, bz, bx + width - 1, Y_F2 + 4, bz, "air")
            for w in range(width):
                self.b(bx + w, Y_F1 + 1 + i, bz, "spruce_stairs", {"facing": facing})
            for w in (-1, width):                                # guard rails on the floor opening
                side = bx + w
                below = self.s.blocks.get((side + BX, Y_F2, bz + BZ))
                above = self.s.blocks.get((side + BX, Y_F2 + 1, bz + BZ))
                if below and below[0] != "minecraft:air" and \
                        (not above or above[0] in ("minecraft:air", "minecraft:" + CARPET)):
                    self.b(side, Y_F2 + 1, bz, RAIL)

    def stair_down(self, bx, bz0, direction=-1):
        """Basement stair, feet y1 -> F1 slab top y5."""
        facing = "north" if direction < 0 else "south"
        for i in range(4):
            bz = bz0 + i * direction
            self.f(bx, 2 + i, bz, bx, Y_F1 + 4, bz, "air")
            self.b(bx, 1 + i, bz, "spruce_stairs", {"facing": facing})
            for w in (-1, 1):                                    # guard rails on the opening
                side = bx + w
                below = self.s.blocks.get((side + BX, Y_F1, bz + BZ))
                above = self.s.blocks.get((side + BX, Y_F1 + 1, bz + BZ))
                if below and below[0] not in ("minecraft:air", "minecraft:white_concrete") and \
                        (not above or above[0] == "minecraft:air"):
                    self.b(side, Y_F1 + 1, bz, RAIL)

    # ---- site --------------------------------------------------------------
    def site(self):
        self.sf(0, 1, 0, SX - 1, 2, SZ - 1, "dirt")
        self.sf(0, GRADE, 0, SX - 1, GRADE, SZ - 1, "grass_block")
        # parking court south of the building + drive apron toward N 1st St (west)
        self.sf(0, GRADE, 28, SX - 1, GRADE, 36, LOT)
        self.sf(0, GRADE + 1, 28, SX - 1, GRADE + 1, 28,
                "smooth_stone_slab", {"type": "bottom"})        # curb stays steppable
        for x in range(8, 52, 5):                                  # stall stripes
            self.sf(x, GRADE, 33, x, GRADE, 35, STRIPE)
        # continuous sidewalk along the entries + walks to the doors
        self.sf(10, GRADE, 23, 45, GRADE, 24, WALK)
        for x0, x1 in ((13, 15), (23, 25), (26, 28), (30, 32), (39, 41)):
            self.sf(x0, GRADE, 22, x1, GRADE, 23, WALK)
        # rear concrete patio pads at slab height (flush thresholds)
        for x0, x1 in ((13, 15), (23, 25), (27, 29), (39, 41)):
            self.sf(x0, Y_F1, 6, x1, Y_F1, 7, WALK)
        # gravel landscape border against the walls + shrub line
        for bx in range(34):
            zf = SOUTH.get(bx, 12)
            if zf + 1 <= 16:
                self.f(bx, GRADE, zf + 1, bx, GRADE, zf + 1, "gravel")
            nf = NORTH.get(bx, 2)
            if nf == 2:
                self.b(bx, GRADE, 1, "gravel")
        for bz in range(3, 12):
            self.b(0, GRADE, bz - 1, "gravel")
            self.b(33, GRADE, bz - 1, "gravel")
        for bx in (1, 7, 13, 20, 25, 33):
            zf = SOUTH.get(bx, 12)
            if zf == 12:
                self.b(bx, GRADE + 1, zf + 1, "azalea_leaves", {"persistent": "true"})
        for x, z in ((5, 10), (51, 12), (50, 24)):                 # site trees
            self.sf(x, 4, z, x, 8, z, "oak_log", {"axis": "y"})
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    for dy in range(6, 10):
                        if abs(dx) + abs(dz) + (dy - 6) // 2 <= 4:
                            self.sb(x + dx, dy, z + dz, "oak_leaves", {"persistent": "true"})

    # ---- shell -------------------------------------------------------------
    def shell(self):
        for bx in range(34):
            sf, nf = SOUTH.get(bx, 12), NORTH.get(bx, 2)
            for bz in range(nf, sf + 1):
                if self.is_wall(bx, bz):
                    self.b(bx, Y_F1, bz, WAINSCOT)                 # brick base
                    self.f(bx, Y_F1 + 1, bz, bx, Y_F1 + 4, bz, SIDING)
                    self.b(bx, Y_F2, bz, SIDING)
                    self.f(bx, Y_F2 + 1, bz, bx, Y_F2 + 4, bz, SIDING)
                else:
                    self.b(bx, Y_F1, bz, LVP)
                    self.b(bx, Y_F2, bz, LVP)
                    self.f(bx, Y_F1 + 1, bz, bx, Y_F1 + 3, bz, "air")
                    self.f(bx, Y_F2 + 1, bz, bx, Y_F2 + 3, bz, "air")
                    # drywall ceilings; bump patios/balconies keep deck/gable overhead
                    if bz >= 2 or NORTH.get(bx, 2) == 2:
                        self.b(bx, Y_F1 + 4, bz, IWALL)
                        self.b(bx, Y_F2 + 4, bz, IWALL)
                self.b(bx, Y_AT, bz, IWALL)                        # attic floor
        # basement box under the main rectangle (garages/porch are slab-on-grade)
        for bx in range(34):
            for bz in range(2, 13):
                self.b(bx, Y_B, bz, BFLOOR)
                edge = bz in (2, 12) or not self.footprint(bx - 1, bz) \
                    or not self.footprint(bx + 1, bz)
                self.f(bx, 1, bz, bx, 3, bz, BWALL if edge else "air")
        # white frieze band at the second-floor ceiling line
        for bx in range(34):
            self.b(bx, Y_F2 + 4, SOUTH.get(bx, 12), TRIM)
            if NORTH.get(bx, 2) == 2:
                self.b(bx, Y_F2 + 4, 2, TRIM)
        for bz in range(2, 13):
            self.b(0, Y_F2 + 4, bz, TRIM)
            self.b(33, Y_F2 + 4, bz, TRIM)

    # ---- facades -------------------------------------------------------------
    def south_facade(self):
        # west sliver (deepest recess plane)
        self.win(1, 12, Y_F1 + 2, w=1, h=1)
        self.win(1, 12, Y_F2 + 2, w=1, h=2)
        # bay 1: door + small window below, tall window + round window above
        self.door(3, 16)
        self.win(5, 16, Y_F1 + 2, w=1, h=1)
        self.win(3, 16, Y_F2 + 2, w=2, h=2)
        # recess A: two garage doors + windows above + shed canopy
        self.gdoor(6, 7, 14)
        self.gdoor(9, 10, 14)
        self.win(6, 14, Y_F2 + 2, w=2, h=2)
        self.win(9, 14, Y_F2 + 2, w=2, h=2)
        self.shed(6, 11, 14, 16, Y_F2 - 1)
        # bay 2 (door after windows: the bx14 window jamb lands in the door cell)
        self.win(14, 16, Y_F1 + 2, w=1, h=1)
        self.win(12, 16, Y_F2 + 2, w=2, h=2)
        self.door(13, 16)
        # covered porch, deep recess bx15-17: concrete pad, posts, shed roof
        self.f(15, Y_F1, 13, 17, Y_F1, 16, WALK)
        self.door(16, 12)
        self.win(15, 12, Y_F2 + 2, w=2, h=2)
        self.shed(15, 17, 13, 16, Y_F2 - 1)
        self.b(16, Y_F2 - 2, 15, "lantern", {"hanging": "true"})
        # bay 3
        self.door(19, 16)
        self.win(21, 16, Y_F1 + 2, w=1, h=1)
        self.win(19, 16, Y_F2 + 2, w=2, h=2)
        # recess C: entry door flanked by two single garage doors + canopy
        self.gdoor(22, 23, 14)
        self.door(24, 14)
        self.gdoor(25, 26, 14)
        self.win(24, 14, Y_F2 + 2, w=2, h=2)
        self.shed(22, 27, 14, 16, Y_F2 - 1)
        # bay 4
        self.door(29, 16)
        self.win(31, 16, Y_F1 + 2, w=1, h=1)
        self.win(29, 16, Y_F2 + 2, w=2, h=2)
        # east sliver
        self.win(32, 12, Y_F1 + 2, w=1, h=1)
        self.win(32, 12, Y_F2 + 2, w=1, h=2)
        # stoops + garage aprons (half-steps up from the walks/lot)
        for bx in (3, 13, 19, 29):
            self.b(bx, Y_F1, 17, "smooth_stone_slab", {"type": "bottom"})
        self.f(16, Y_F1, 17, 17, Y_F1, 17, "smooth_stone_slab", {"type": "bottom"})
        self.f(6, Y_F1, 15, 11, Y_F1, 15, "smooth_stone_slab", {"type": "bottom"})
        self.f(22, Y_F1, 15, 27, Y_F1, 15, "smooth_stone_slab", {"type": "bottom"})
        # entry lanterns beside the bay doors + address sign
        for bx in (4, 12, 20, 30):
            self.b(bx, Y_F1 + 3, 17, "lantern", {"hanging": "false"})
        sign = nbt.Compound({
            "id": nbt.String("minecraft:sign"),
            "is_waxed": nbt.Byte(0),
            "front_text": nbt.Compound({
                "color": nbt.String("black"),
                "has_glowing_text": nbt.Byte(0),
                "messages": nbt.List[nbt.String]([nbt.String('{"text":"2730"}'),
                                                nbt.String('{"text":""}'),
                                                nbt.String('{"text":""}'),
                                                nbt.String('{"text":""}')])}),
        })
        self.s.set((5 + BX, Y_F1 + 2, 17 + BZ), "birch_wall_sign",
                   {"facing": "south", "waterlogged": "false"}, sign)

    def north_facade(self):
        for x0, x1 in (BUMP1, BUMP2):
            # covered patio at grade under the balcony
            self.f(x0, Y_F1 + 1, 0, x1, Y_F1 + 4, 0, "air")
            self.f(x0 + 1, Y_F1 + 1, 1, x1 - 1, Y_F1 + 4, 1, "air")
            self.f(x0, Y_F1, 0, x1, Y_F1, 1, WALK)
            # open balcony deck above with railing on the face
            self.f(x0, Y_F2, 0, x1, Y_F2, 1, DECK)
            self.f(x0, Y_F2 + 1, 0, x1, Y_F2 + 4, 0, "air")
            self.f(x0, Y_F2 + 1, 0, x1, Y_F2 + 1, 0, RAIL)
            self.b(x0, Y_F2 + 2, 0, RAIL)
            self.b(x1, Y_F2 + 2, 0, RAIL)
            # gable over the bump
            mid = (x0 + x1) // 2
            for bx in range(x0 - 1, x1 + 2):
                peak = Y_AT + 3 - abs(bx - mid)
                if peak > Y_AT:
                    self.f(bx, Y_AT, 0, bx, peak, 0, SIDING)
            # rear doors: patio slider below, balcony door above
            cx = (x0 + x1) // 2
            self.slider(cx - 1, 2, Y_F1)
            self.door(cx, 2, y=Y_F2, facing="north")
            self.win(x0 + 1, 2, Y_F2 + 1, w=1, h=1)
        # flat rear walls: patio sliders + windows, AC condenser pads
        for bx in (3, 13, 17, 30):
            self.slider(bx, 2, Y_F1)
        for bx in (1, 18, 32):
            self.win(bx, 2, Y_F1 + 2, w=1, h=1)
        for bx in (1, 3, 12, 17, 20, 29, 32):
            self.win(bx, 2, Y_F2 + 2, w=1, h=2)
        for bx in (4, 12, 19, 30):
            self.f(bx, GRADE + 1, 1, bx, GRADE + 1, 1, "gray_concrete")
        for bx in (1, 2, 10, 11, 16, 17, 27, 28, 32):              # basement windows
            self.b(bx, 2, 2, WINDOW)

    def end_walls(self):
        for bz in (5, 9):
            self.win(0, bz, Y_F2 + 2, w=1, h=1)
            self.win(33, bz, Y_F2 + 2, w=1, h=1)
        self.win(0, 7, Y_F1 + 2, w=1, h=1)
        self.win(33, 7, Y_F1 + 2, w=1, h=1)

    # ---- roof ------------------------------------------------------------------
    def roof(self):
        mask = {(bx, bz) for bx in range(34) for bz in range(17)
                if self.footprint(bx, bz)}
        over = set(mask)
        for bx, bz in mask:
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    over.add((bx + dx, bz + dz))
        over = {c for c in over if -1 <= c[0] <= 34 and -1 <= c[1] <= 17}

        def edge_dist(bx, bz):
            d = 0
            while d < 10:
                ring = d + 1
                if any((bx + dx, bz + dz) not in over
                       for dx in range(-ring, ring + 1)
                       for dz in range(-ring, ring + 1)
                       if max(abs(dx), abs(dz)) == ring):
                    return d
                d += 1
            return d

        for bx, bz in over:
            d = edge_dist(bx, bz)
            self.b(bx, Y_AT + d, bz, ROOF)
            if d == 0:
                self.b(bx, Y_AT - 1, bz, TRIM)                    # white eave fascia
        # south cross-gables: N-S ridges + gable triangles on the bay faces
        for x0, x1 in BAYS:
            mid = (x0 + x1) // 2
            for bx in range(x0, x1 + 1):
                peak = max(Y_AT + 1, Y_AT + 3 - abs(bx - mid))
                for bz in range(12, 17):
                    self.f(bx, Y_AT + 1, bz, bx, Y_AT + 6, bz, "air")
                    self.b(bx, peak, bz, ROOF)
                self.f(bx, Y_AT + 1, 16, bx, peak, 16, SIDING)    # gable triangle
            self.b(mid, Y_AT + 1, 16, FAN)                        # round gable window
            self.f(mid, Y_AT + 3, 12, mid, Y_AT + 3, 16, RIDGE)
        for bx in (9, 25):                                        # roof vents
            self.b(bx, Y_AT + 3, 4, "gray_concrete")

    # ---- interiors -------------------------------------------------------------
    def party_walls(self):
        for bx in PARTY:
            sf = min(SOUTH.get(bx - 1, 12), SOUTH.get(bx, 12))
            self.f(bx, 1, 2, bx, Y_AT - 1, sf, PWALL)

    def unit1(self):
        """bx0-8: 4BR/2BA, one-car garage under recess A."""
        # F1 partitions + floors
        self.f(5, Y_F1 + 1, 8, 5, Y_F1 + 4, 13, IWALL)             # garage west wall
        self.f(1, Y_F1 + 1, 8, 4, Y_F1 + 4, 8, IWALL)              # living/hall
        self.f(5, Y_F1 + 1, 7, 7, Y_F1 + 4, 7, IWALL)              # garage north wall
        self.f(3, Y_F1 + 1, 5, 7, Y_F1 + 4, 5, IWALL)              # kitchen/dining split
        self.f(3, Y_F1 + 1, 5, 3, Y_F1 + 4, 6, IWALL)              # bath east wall
        self.f(5, Y_F1, 8, 7, Y_F1, 13, GFLOOR)
        self.f(5, Y_F1, 3, 7, Y_F1, 7, TILE)
        # F2 carpet first (on the slab), then partitions overwrite it in wall cells
        self.f(1, Y_F2 + 1, 2, 7, Y_F2 + 1, 15, CARPET)
        self.f(1, Y_F2 + 1, 6, 7, Y_F2 + 4, 6, IWALL)
        self.f(4, Y_F2, 2, 4, Y_F2 + 4, 6, IWALL)
        self.f(4, Y_F2 + 1, 7, 4, Y_F2 + 4, 15, IWALL)
        self.f(5, Y_F2 + 1, 9, 7, Y_F2 + 4, 9, IWALL)
        self.f(1, Y_F2, 2, 2, Y_F2 + 4, 5, IWALL)              # ensuite/WIC
        self.f(1, Y_F2 + 1, 3, 2, Y_F2 + 1, 3, "quartz_block")
        # basement room, then stairs (carves must precede step placement)
        self.f(1, 1, 3, 7, 3, 11, "air")
        self.stair_up(3, 9)                                        # living room run
        self.stair_down(7, 9, direction=1)                         # basement stair off garage
        # doorways (after stairs so guard rails don't fill them)
        self.open_door(2, 8, Y_F1)                                 # living->hall
        self.open_door(4, 5, Y_F1)                                 # dining->kitchen
        self.open_door(3, 6, Y_F1)                                 # bath door
        self.open_door(5, 13, Y_F1)                                # garage->living
        self.open_door(4, 4, Y_F2)                                 # stair hall->rear bed
        self.open_door(5, 6, Y_F2)                                 # rear bed->hall
        self.open_door(5, 9, Y_F2)
        self.open_door(4, 12, Y_F2)                                # front beds (bx4 railed at z5-9)
        self.f(1, Y_F1 + 1, 3, 4, Y_F1 + 1, 3, COUNTER)
        self.f(1, Y_F1 + 2, 3, 4, Y_F1 + 2, 3, CTOP, {"type": "top"})
        self.f(1, Y_F1 + 1, 4, 1, Y_F1 + 1, 5, COUNTER)
        self.f(1, Y_F1 + 2, 4, 1, Y_F1 + 2, 5, CTOP, {"type": "top"})
        self.b(2, Y_F1 + 1, 3, "polished_blackstone")
        self.f(1, Y_F1 + 3, 3, 4, Y_F1 + 3, 3, COUNTER)
        self.b(1, Y_F1 + 1, 10, "polished_blackstone")             # fireplace
        self.b(1, Y_F1 + 2, 10, "black_stained_glass")
        self.b(1, 1, 3, "furnace")
        self.b(2, 1, 3, "smooth_quartz")
        self.b(3, 3, 7, "lantern", {"hanging": "true"})
        self.b(6, 3, 10, "lantern", {"hanging": "true"})
        for bx, bz in ((2, 9), (6, 12), (6, 4)):
            self.b(bx, Y_F2 + 4, bz, "sea_lantern")
        self.rooms["u1_living"] = [2 + BX, 5, 13 + BZ]
        self.rooms["u1_kitchen"] = [2 + BX, 5, 4 + BZ]
        self.rooms["u1_primary"] = [2 + BX, 10, 12 + BZ]
        self.rooms["u1_basement"] = [4 + BX, 1, 9 + BZ]

    def unit2(self):
        """bx8-15: 3BR/2BA, garage in recess A east, living in bay 2."""
        # F1 partitions + floors
        self.f(9, Y_F1 + 1, 8, 9, Y_F1 + 4, 13, IWALL)             # garage west wall
        self.f(11, Y_F1 + 1, 8, 11, Y_F1 + 4, 13, IWALL)           # garage east wall
        self.f(10, Y_F1 + 1, 7, 14, Y_F1 + 4, 7, IWALL)            # hall wall
        self.f(10, Y_F1 + 1, 5, 10, Y_F1 + 4, 7, IWALL)
        self.f(10, Y_F1 + 1, 3, 14, Y_F1 + 4, 5, IWALL)            # kitchen/bath row
        self.f(12, Y_F1 + 1, 3, 12, Y_F1 + 4, 5, IWALL)
        self.f(9, Y_F1, 8, 10, Y_F1, 13, GFLOOR)
        self.f(10, Y_F1, 3, 14, Y_F1, 7, TILE)
        # F2 partitions + carpet
        self.f(9, Y_F2 + 1, 2, 14, Y_F2 + 1, 15, CARPET)
        self.f(9, Y_F2 + 1, 6, 14, Y_F2 + 4, 6, IWALL)
        self.f(11, Y_F2, 2, 11, Y_F2 + 4, 6, IWALL)
        self.f(9, Y_F2 + 1, 9, 11, Y_F2 + 4, 9, IWALL)
        self.f(12, Y_F2 + 1, 3, 14, Y_F2 + 1, 3, "quartz_block")
        # basement room + stairs
        self.f(9, 1, 3, 14, 3, 11, "air")
        self.stair_up(13, 9)
        self.stair_down(10, 9, direction=1)                        # basement stair in garage
        # doorways
        self.open_door(12, 7, Y_F1)                                # living->hall
        self.open_door(11, 5, Y_F1)
        self.open_door(13, 5, Y_F1)
        self.open_door(11, 13, Y_F1)                               # garage->living
        self.open_door(11, 4, Y_F2)                                # E bed->W bed (bx12/bx14 railed)
        self.open_door(10, 6, Y_F2)                                # W bed->hall
        self.f(10, Y_F1 + 1, 3, 14, Y_F1 + 1, 3, COUNTER)
        self.f(10, Y_F1 + 2, 3, 14, Y_F1 + 2, 3, CTOP, {"type": "top"})
        self.b(12, Y_F1 + 1, 3, "polished_blackstone")
        self.f(10, Y_F1 + 3, 3, 14, Y_F1 + 3, 3, COUNTER)
        self.b(14, Y_F1 + 1, 11, "polished_blackstone")
        self.b(14, Y_F1 + 2, 11, "black_stained_glass")
        self.b(9, 1, 3, "furnace")
        self.b(12, 3, 7, "lantern", {"hanging": "true"})
        for bx, bz in ((12, 4), (13, 12)):
            self.b(bx, Y_F2 + 4, bz, "sea_lantern")
        self.rooms["u2_living"] = [13 + BX, 5, 13 + BZ]

    def unit3(self):
        """bx15-21: 2BR/1BA, covered-porch entry, bay 3 living room."""
        # F1 partitions + floors
        self.f(16, Y_F1 + 1, 7, 20, Y_F1 + 4, 7, IWALL)            # living/hall
        self.f(16, Y_F1 + 1, 5, 16, Y_F1 + 4, 7, IWALL)
        self.f(16, Y_F1 + 1, 3, 20, Y_F1 + 4, 5, IWALL)            # kitchen/bath row
        self.f(18, Y_F1 + 1, 3, 18, Y_F1 + 4, 5, IWALL)
        self.f(16, Y_F1, 3, 17, Y_F1, 5, TILE)
        # F2 partitions + carpet
        self.f(16, Y_F2 + 1, 2, 20, Y_F2 + 1, 15, CARPET)
        self.f(16, Y_F2 + 1, 6, 20, Y_F2 + 4, 6, IWALL)
        self.f(18, Y_F2, 2, 18, Y_F2 + 4, 6, IWALL)
        self.f(16, Y_F2 + 1, 9, 17, Y_F2 + 4, 9, IWALL)
        self.f(19, Y_F2 + 1, 3, 20, Y_F2 + 1, 3, "quartz_block")
        # basement room + stairs
        self.f(16, 1, 3, 20, 3, 11, "air")
        self.stair_up(19, 9)
        self.stair_down(16, 8)
        # doorways
        self.open_door(20, 7, Y_F1)                                # living->corridor
        self.open_door(19, 5, Y_F1)                                # corridor->kitchen
        self.open_door(20, 5, Y_F1)                                # corridor->bath
        self.open_door(18, 4, Y_F2)                                # NE bed->NW bed
        self.open_door(17, 6, Y_F2)                                # NW bed->hall (bx20 railed)
        self.f(16, Y_F1 + 1, 3, 18, Y_F1 + 1, 3, COUNTER)
        self.f(16, Y_F1 + 2, 3, 18, Y_F1 + 2, 3, CTOP, {"type": "top"})
        self.b(17, Y_F1 + 1, 3, "polished_blackstone")
        self.f(16, Y_F1 + 3, 3, 18, Y_F1 + 3, 3, COUNTER)
        self.b(20, Y_F1 + 1, 10, "polished_blackstone")
        self.b(20, Y_F1 + 2, 10, "black_stained_glass")
        self.b(16, 1, 3, "furnace")
        self.b(18, 3, 7, "lantern", {"hanging": "true"})
        for bx, bz in ((17, 4), (19, 12)):
            self.b(bx, Y_F2 + 4, bz, "sea_lantern")
        self.rooms["u3_living"] = [19 + BX, 5, 13 + BZ]
        self.rooms["u3_hall"] = [17 + BX, 10, 8 + BZ]

    def unit4(self):
        """bx21-27: 4BR/2BA, entry foyer between two garage bays, rear balcony."""
        # F1 partitions + floors
        self.f(22, Y_F1 + 1, 8, 26, Y_F1 + 4, 8, IWALL)            # garage/house
        self.f(22, Y_F1 + 1, 5, 26, Y_F1 + 4, 5, IWALL)            # kitchen/family
        self.f(22, Y_F1 + 1, 3, 22, Y_F1 + 4, 5, IWALL)            # laundry wall
        self.f(23, Y_F1 + 1, 9, 23, Y_F1 + 4, 13, IWALL)           # foyer walls
        self.f(25, Y_F1 + 1, 9, 25, Y_F1 + 4, 13, IWALL)
        self.f(22, Y_F1, 9, 26, Y_F1, 13, GFLOOR)
        self.f(24, Y_F1, 9, 24, Y_F1, 13, LVP)                     # foyer corridor
        self.f(22, Y_F1, 3, 26, Y_F1, 4, TILE)
        # F2 carpet first, then partitions (bx26 z9 left open for the stair landing)
        self.f(22, Y_F2 + 1, 2, 26, Y_F2 + 1, 15, CARPET)
        self.f(22, Y_F2 + 1, 6, 26, Y_F2 + 4, 6, IWALL)
        self.f(24, Y_F2, 2, 24, Y_F2 + 4, 6, IWALL)
        self.f(22, Y_F2 + 1, 9, 23, Y_F2 + 4, 9, IWALL)
        self.f(25, Y_F2 + 1, 9, 25, Y_F2 + 4, 9, IWALL)
        self.f(24, Y_F2 + 1, 3, 26, Y_F2 + 1, 3, "quartz_block")
        # basement room + stacked stairwell (up run z4-8, down run z9-12, same column)
        self.f(22, 1, 3, 26, 3, 11, "air")
        self.stair_up(26, 4, direction=1)
        self.stair_down(26, 9, direction=1)
        # doorways
        self.open_door(24, 8, Y_F1)                                # foyer->house
        self.open_door(23, 10, Y_F1)                               # foyer->garage W
        self.open_door(25, 13, Y_F1)                               # foyer->garage E
        self.open_door(25, 8, Y_F1)                                # garage E->family
        self.open_door(22, 8, Y_F1)                                # garage W->family
        self.open_door(23, 5, Y_F1)
        self.open_door(25, 5, Y_F1)
        self.open_door(24, 4, Y_F2)                                # NE bed->NW bed
        self.open_door(23, 6, Y_F2)                                # NW bed->hall (bx25 railed)
        self.f(22, Y_F1 + 1, 3, 24, Y_F1 + 1, 3, COUNTER)
        self.f(22, Y_F1 + 2, 3, 24, Y_F1 + 2, 3, CTOP, {"type": "top"})
        self.b(23, Y_F1 + 1, 3, "polished_blackstone")
        self.f(22, Y_F1 + 3, 3, 24, Y_F1 + 3, 3, COUNTER)
        self.f(22, Y_F1 + 1, 4, 22, Y_F1 + 2, 4, "quartz_block")   # W/D closet
        self.b(22, Y_F1 + 1, 6, "polished_blackstone")             # fireplace, party wall
        self.b(22, Y_F1 + 2, 6, "black_stained_glass")
        self.b(22, 1, 3, "furnace")
        self.b(24, 3, 7, "lantern", {"hanging": "true"})
        for bx, bz in ((25, 4), (24, 12)):
            self.b(bx, Y_F2 + 4, bz, "sea_lantern")
        self.rooms["u4_family"] = [24 + BX, 5, 6 + BZ]
        self.rooms["u4_balcony"] = [24 + BX, 10, 1 + BZ]
        self.rooms["u4_garage"] = [24 + BX, 5, 11 + BZ]

    def unit5(self):
        """bx27-33: 3BR/2BA, bay 4 entry + living, no garage."""
        # F1 partitions + floors
        self.f(28, Y_F1 + 1, 7, 32, Y_F1 + 4, 7, IWALL)
        self.f(28, Y_F1 + 1, 5, 28, Y_F1 + 4, 7, IWALL)
        self.f(28, Y_F1 + 1, 3, 32, Y_F1 + 4, 5, IWALL)
        self.f(30, Y_F1 + 1, 3, 30, Y_F1 + 4, 5, IWALL)
        self.f(28, Y_F1, 3, 32, Y_F1, 5, TILE)
        # F2 carpet first, then partitions
        self.f(28, Y_F2 + 1, 2, 32, Y_F2 + 1, 15, CARPET)
        self.f(28, Y_F2 + 1, 6, 32, Y_F2 + 4, 6, IWALL)
        self.f(30, Y_F2, 2, 30, Y_F2 + 4, 6, IWALL)
        self.f(28, Y_F2 + 1, 9, 29, Y_F2 + 4, 9, IWALL)
        self.f(30, Y_F2 + 1, 3, 32, Y_F2 + 1, 3, "quartz_block")
        # basement room + stairs
        self.f(28, 1, 3, 32, 3, 11, "air")
        self.stair_up(31, 9)
        self.stair_down(28, 8)
        # doorways (clear of the bx28-29 stairwell rails)
        self.open_door(30, 7, Y_F1)
        self.open_door(30, 5, Y_F1)
        self.open_door(32, 5, Y_F1)
        self.open_door(30, 4, Y_F2)                                # E bed->W bed
        self.open_door(29, 6, Y_F2)                                # W bed->hall (bx32 railed)
        self.f(28, Y_F1 + 1, 3, 30, Y_F1 + 1, 3, COUNTER)
        self.f(28, Y_F1 + 2, 3, 30, Y_F1 + 2, 3, CTOP, {"type": "top"})
        self.b(29, Y_F1 + 1, 3, "polished_blackstone")
        self.f(28, Y_F1 + 3, 3, 30, Y_F1 + 3, 3, COUNTER)
        self.b(32, Y_F1 + 1, 10, "polished_blackstone")
        self.b(32, Y_F1 + 2, 10, "black_stained_glass")
        self.b(28, 1, 3, "furnace")
        self.b(30, 3, 7, "lantern", {"hanging": "true"})
        for bx, bz in ((30, 4), (30, 12)):
            self.b(bx, Y_F2 + 4, bz, "sea_lantern")
        self.rooms["u5_living"] = [30 + BX, 5, 13 + BZ]

    def interiors(self):
        self.party_walls()
        self.unit1(); self.unit2(); self.unit3(); self.unit4(); self.unit5()
        for bx in (8, 24):                                        # canopy lights
            self.b(bx, Y_F2 - 2, 15, "lantern", {"hanging": "true"})
        for bx, bz in ((3, 11), (6, 11), (12, 11), (16, 10), (19, 13), (24, 6),
                       (30, 10), (10, 4), (2, 4)):
            self.b(bx, Y_F1 + 4, bz, "sea_lantern")

    # ---- cameras -----------------------------------------------------------------
    def views(self):
        def view(id, pos, target, label, fov=70, spawn=False):
            self.s.view(id, list(pos),
                        [{"id": "overview", **self.s.look_at(list(pos), list(target)), "fov": fov}],
                        label=label, spawn=spawn)
            self.s.views[-1]["render_distance"] = 24
        c = (27, 10, 14)
        view("spawn", (27, 12, 39), c, "South approach — parking court and full facade", 68, True)
        view("aerial_sw", (-8, 30, 44), c, "Southwest aerial — sawtooth facade and hip roof", 62)
        view("aerial_ne", (60, 30, -8), c, "Northeast aerial — rear balconies and roof", 62)
        view("front", (27, 7, 38), (27, 11, 15), "South elevation — gabled bays, canopies, porch", 76)
        view("west_front", (4, 7, 32), (18, 10, 15), "West end — bay 1 entry and garage recess", 78)
        view("porch", (27.5, 5, 21), (27, 7, 18), "Covered porch — center unit entry", 85)
        view("garages", (16.5, 6, 25), (19, 7, 20), "Recess A — garage doors under shed canopy", 80)
        view("rear", (27, 8, -2), (27, 10, 8), "North elevation — balcony bumps and patios", 76)
        view("balcony", (35.5, 10, 6.5), (35, 11, 9), "Unit 4 balcony — wood rail deck", 82)
        view("u1_living", (15.5, 5, 21), (12, 6, 16), "Unit 1 — living room and entry foyer", 85)
        view("u1_kitchen", (15.5, 5, 13), (13.5, 6, 9.5), "Unit 1 — kitchen, rear counters", 85)
        view("u1_primary", (13.5, 10, 18), (13.5, 11, 13), "Unit 1 — front bedroom, second floor", 85)
        view("u1_hall_f2", (16.5, 10, 14), (14, 11, 11), "Unit 1 — F2 hall and stairwell rail", 85)
        view("u1_garage", (17.5, 5, 19), (18, 4, 14), "Unit 1 — garage and basement stair", 85)
        view("u2_living", (24.5, 5, 17), (24, 6, 14), "Unit 2 — living room toward stair", 85)
        view("u2_hall_f2", (21.5, 10, 13.5), (24, 11, 10), "Unit 2 — F2 hall to stair landing", 85)
        view("u2_garage", (21.5, 5, 19), (21, 3, 16), "Unit 2 — garage and basement stair", 85)
        view("u3_living", (30.5, 5, 14), (30, 6, 19), "Unit 3 — bay living room", 85)
        view("u3_bed_f2", (30.5, 10, 10.5), (29, 11, 8), "Unit 3 — F2 landing and bedroom", 85)
        view("u4_family", (36.5, 5, 13), (35, 6, 11), "Unit 4 — family room behind garage", 85)
        view("u4_garage", (36.5, 5, 16), (36, 6, 20), "Unit 4 — garage bay interior", 85)
        view("u4_stair", (35.5, 5, 12), (37, 7, 11), "Unit 4 — stacked stairwell from hall", 85)
        view("u4_hall_f2", (37.5, 10, 16), (35, 11, 14), "Unit 4 — F2 landing to hall", 85)
        view("u5_living", (40.5, 5, 18), (42, 6, 15), "Unit 5 — living room toward stair", 85)
        view("u5_bed_f2", (40.5, 10, 10.5), (42, 11, 10), "Unit 5 — W bedroom and landing", 85)
        view("u1_basement", (14.5, 1, 10), (13, 2, 8), "Unit 1 — basement level", 85)
        view("u4_basement", (37.5, 1, 14), (37, 3, 17), "Unit 4 — basement stair up", 85)
        view("east_end", (52, 7, 20), (44, 9, 14), "East end wall and bay 4", 76)
        view("rear_patio", (35.5, 5, 4), (35, 6, 8), "Rear covered patio under balcony", 82)
        view("court_high", (27, 22, 46), (27, 8, 16), "Parking court — high overview", 66)
        view("top_down", (27, 46, 14), (27, 10, 14.6), "Roof plan — top-down aerial", 60)

    def build(self, path):
        self.site(); print("site", len(self.s.blocks), flush=True)
        self.shell(); print("shell", len(self.s.blocks), flush=True)
        self.south_facade(); self.north_facade(); self.end_walls()
        self.roof(); print("roof", len(self.s.blocks), flush=True)
        self.interiors(); print("interiors", len(self.s.blocks), flush=True)
        self.views()
        stats = {
            "revision": self.revision,
            "address": "2730 N 1st St, Lincoln, NE 68521 (Salt Creek Townhomes)",
            "size": self.s.size,
            "bounding_volume": math.prod(self.s.size),
            "block_records": len(self.s.blocks),
            "solid_blocks": sum(n != "minecraft:air" for n, _, _ in self.s.blocks.values()),
            "scale": "1 block per metre",
            "building_footprint_m": [32.8, 15.7],
            "source_footprint": "OpenStreetMap way 1381838986",
            "units": {"u1": "4BR/2BA + 1-car garage", "u2": "3BR/2BA + 1-car garage",
                      "u3": "2BR/1BA, porch entry", "u4": "4BR/2BA + 2-car garage + balcony",
                      "u5": "3BR/2BA"},
            "north": "-Z",
            "rooms": self.rooms,
            "views": len(self.s.views),
        }
        result = self.s.save(path)
        Path(path).with_suffix(".model.json").write_text(json.dumps(stats, indent=2))
        print(json.dumps({**result, **stats}, indent=2), flush=True)
        return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--revision", type=int, default=1)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    SaltCreek(args.revision).build(args.output)
