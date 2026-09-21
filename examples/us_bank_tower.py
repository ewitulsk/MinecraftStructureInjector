"""U.S. Bank Tower (233 S 13th St, Lincoln NE) — authored frame, baked floors.

The real tower is a ~14-storey white high-rise: a glazed lobby podium,
an office shaft of alternating white fins and window strips, and a
mechanical crown. Here the frame is hand-authored; every office floor is
a procgen region (office_floor) baked before submit, and a straight-run
stair core ties the stack together so the whole tower is walkable from
the street door.

Usage: python examples/us_bank_tower.py <outdir>
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))
from structurelab import Structure          # noqa: E402
from procgen import bake                    # noqa: E402

W, D = 40, 30          # footprint (x, z)
FLOORS = 13            # office floors above the lobby
FLOOR_H = 4            # storey height
LOBBY_H = 6            # taller glazed podium
H = LOBBY_H + FLOORS * FLOOR_H + 4   # + crown

WHITE = "white_concrete"
GLASS = "glass"
SLAB = "smooth_stone"
STONE = "stone_bricks"
TRIM = "quartz_block"


def build() -> Structure:
    s = Structure((W, H, D))
    lobby_top = LOBBY_H

    # --- ground slab
    for x in range(W):
        for z in range(D):
            s.set((x, 0, z), SLAB)

    # --- podium: glazed lobby walls, 3-wide door on the -z (street) face
    for x in range(W):
        for z in (0, D - 1):
            for y in range(lobby_top):
                door = z == 0 and abs(x - W // 2) <= 1 and y < 4
                s.set((x, y, z), "air" if door else
                      (GLASS if 1 <= y <= 4 else WHITE))
    for z in range(D):
        for x in (0, W - 1):
            for y in range(lobby_top):
                s.set((x, y, z), GLASS if 1 <= y <= 4 else WHITE)

    # --- office shaft: white fins + glass strips, slab every storey
    for f in range(FLOORS):
        y0 = lobby_top + f * FLOOR_H
        y1 = y0 + FLOOR_H - 1
        # floor slab; the next storey's slab doubles as this ceiling
        for x in range(W):
            for z in range(D):
                s.set((x, y0, z), SLAB)
        for x in range(W):
            for z in (0, D - 1):
                for y in range(y0 + 1, y1 + 1):
                    fin = (x % 4 == 0)
                    s.set((x, y, z), WHITE if fin else GLASS)
        for z in range(D):
            for x in (0, W - 1):
                for y in range(y0 + 1, y1 + 1):
                    s.set((x, y, z), WHITE if z % 4 == 0 else GLASS)
        # office_floor region on this slab — the stair shaft is inside
        # the region but excluded from walls/desks so it stays an open
        # circulation channel carpeted like the rest of the floor.
        s.region(f"floor_{f + 1:02d}",
                 (1, y0 + 1, 1), (W - 2, y0 + FLOOR_H - 1, D - 2),
                 "office_floor",
                 entrance=[W // 2 - 6, y0 + 1, D - 3],
                 exclude=[[W - 3, 1, W - 2, 8 if f == 0 else 6]])

    # --- stair shaft along the +x wall (cols sx, sx+1, z=1..6): half-
    # storey flights ping-pong between columns so the 4-block rise fits.
    # Pad at z=1..2 (slab+1) is each floor's stand level; flight A climbs
    # +z on col sx to a landing at z=5, flight B climbs -z on col sx+1
    # back onto the next floor's pad. Slab/ceiling rows stay open.
    STA_S = {"facing": "south", "half": "bottom",
             "shape": "straight", "waterlogged": "false"}
    STA_N = {"facing": "north", "half": "bottom",
             "shape": "straight", "waterlogged": "false"}
    sx = W - 3
    # Pass 1: punch the shaft through every slab row (a flight crossing a
    # storey boundary must not be wiped by the next storey's punch).
    for f in range(FLOORS + 1):
        y0 = lobby_top + f * FLOOR_H
        for w in range(2):
            for z in range(1, 7):
                s.set((sx + w, y0, z), "air")
    # Pass 2: pads, landings, flights.
    for f in range(FLOORS):
        y0 = lobby_top + f * FLOOR_H
        for w in range(2):
            for z in (1, 2):
                s.set((sx + w, y0 + 1, z), SLAB)       # storey pad
            s.set((sx + w, y0 + 3, 5), SLAB)           # half landing
        for k in range(2):                             # flight A: +z, col sx
            s.set((sx, y0 + 2 + k, 3 + k), "stone_brick_stairs", STA_S)
        for k in range(2):                             # flight B: -z, col sx+1
            s.set((sx + 1, y0 + 4 + k, 4 - k), "stone_brick_stairs", STA_N)
    # lobby run (lobby is 6 high): A climbs z=2..5, landing z=6,
    # B climbs z=5..3 back to the floor-0 pad (stand y=8)
    for k in range(4):
        s.set((sx, 2 + k, 2 + k), "stone_brick_stairs", STA_S)
    for w in range(2):
        s.set((sx + w, 5, 6), SLAB)
    for k in range(3):
        s.set((sx + 1, 6 + k, 5 - k), "stone_brick_stairs", STA_N)

    # --- crown: solid mechanical penthouse
    for x in range(W):
        for z in range(D):
            for y in range(H - 3, H):
                edge = x in (0, W - 1) or z in (0, D - 1) or y == H - 1
                s.set((x, y, z), TRIM if edge else "air")

    # --- lobby interior: elevator bank look + columns + ceiling lights
    for z in range(4, D - 4, 6):
        for x in range(4, W - 4, 8):
            for y in range(1, lobby_top):
                s.set((x, y, z), TRIM)
    for z in range(3, D - 3, 6):
        for x in range(6, W - 6, 8):
            s.set((x, lobby_top, z), "glowstone")

    # views for the capture loop
    s.view("street", (W // 2, 1, -2), [
        {"id": "front", **Structure.look_at((W // 2, 1, -2), (W // 2, 30, 0))},
        {"id": "up", "yaw": 0, "pitch": -60}])
    s.view("lobby", (W // 2, 1, 4), [
        {"id": "across", "yaw": 0, "pitch": -5}])
    mid = LOBBY_H + 2 * FLOOR_H
    s.view("office", (W // 2, mid + 1, D - 4), [
        {"id": "floor", "yaw": 180, "pitch": -10}])
    return s


def main() -> None:
    outdir = Path(sys.argv[1] if len(sys.argv) > 1 else "artifacts/us_bank")
    outdir.mkdir(parents=True, exist_ok=True)
    s = build()
    bake(s)                      # fill office_floor regions
    result = s.save(outdir / "us_bank_tower.nbt")
    print(result["path"])


if __name__ == "__main__":
    main()
