"""office_floor: enclosed perimeter offices around a corridor spine.

Circulation-first: a 3-wide corridor spine runs the region's x-length at
mid-z, plus a stem to the region's `entrance` (default: -z face center).
Office rooms line the strips on both sides of the corridor — partition
walls divide them, the corridor-facing wall row gets a 2-wide door gap
per room — and each room holds a desk pair. Every room is reachable by
construction: room -> door gap -> corridor -> entrance.

Params (all optional):
    entrance:  [x,y,z] standable position where the stem meets the
               region (defaults to the -z face midpoint).
    floor:     carpet block (default gray_concrete).
    wall:      partition/wall block (default white_concrete).
    desk:      desk block (default spruce_planks).
    room_w:    office width in blocks (default 8).
    exclude:   [[x0,z0,x1,z1], ...] rects that get carpet only — no
               walls or desks (stair shafts, elevator banks).
"""
from __future__ import annotations

from .registry import algorithm


@algorithm("office_floor")
def run(s, region, rng):
    start, end = region["start"], region["end"]
    params = region.get("params", {})
    x0, y0, z0 = (int(v) for v in start)
    x1, y1, z1 = (int(v) for v in end)
    floor_block = params.get("floor", "gray_concrete")
    wall = params.get("wall", "white_concrete")
    desk = params.get("desk", "spruce_planks")
    room_w = max(5, int(params.get("room_w", 8)))
    exclude = params.get("exclude", [])

    def excluded(x, z):
        return any(a <= x <= b and c <= z <= d
                   for a, c, b, d in exclude)

    foot = y0 + 1                      # first air row above the carpet
    entrance = params.get("entrance")
    door = (int(entrance[0]), foot, int(entrance[2])) if entrance else \
        ((x0 + x1) // 2, foot, z0)

    # Carpet the whole region except excluded rects (a shaft's authored
    # pad/stairs must survive); the authored frame owns the slab below.
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            if not excluded(x, z):
                s.set((x, y0, z), floor_block)

    cz = (z0 + z1) // 2
    corridors = [cz - 1, cz, cz + 1]   # spine rows stay clear

    # Recessed ceiling lights: the frame owns the slab row above the
    # region (region top + 1); carve a glowstone well over the spine and
    # each room center so floors aren't pitch black in game.
    light_y = y1 + 1
    for x in range(x0 + 2, x1 - 1, 4):
        s.set((x, light_y, cz), "glowstone")

    def strip(z_lo, z_hi, door_z):
        """Enclosed rooms across [z_lo, z_hi] with a wall row + door
        gaps at `door_z` (the row nearest the corridor)."""
        if z_hi - z_lo < 3:
            return
        spans = []
        x = x0
        while x < x1:
            spans.append((x, min(x + room_w - 1, x1)))
            x += room_w
        for (a, b) in spans:
            # door gap centered in the room's corridor-facing row
            mid = (a + b) // 2
            for gx in range(a, b + 1):
                if abs(gx - mid) >= 1 and not excluded(gx, door_z):
                    for y in (foot, foot + 1, foot + 2):
                        s.set((gx, y, door_z), wall)
            # partition walls between rooms (inside the strip)
            if b < x1:
                for z in range(z_lo, z_hi + 1):
                    if excluded(b, z):
                        continue
                    for y in (foot, foot + 1, foot + 2):
                        s.set((b, y, z), wall)
            # desk pair mid-room, light wells over desk and door gap
            dz = (z_lo + z_hi) // 2
            if not excluded(mid, door_z):
                s.set((mid, light_y, door_z), "glowstone")
            if not excluded(mid, dz):
                s.set((mid, foot, dz), desk)
                s.set((mid, light_y, dz), "glowstone")
            if not excluded(mid + 1, dz):
                s.set((mid + 1, foot, dz), desk)

    strip(z0, cz - 2, cz - 2)
    strip(cz + 2, z1, cz + 2)

    # Stem: clear a 3-wide, 2-tall lane from the door to the spine
    # (through any wall row it crosses) — never the ceiling slab.
    sx = door[0]
    for z in range(min(door[2], cz), max(door[2], cz) + 1):
        for x in (sx - 1, sx, sx + 1):
            if not (x0 <= x <= x1 and z0 <= z <= z1):
                continue
            for y in (foot, foot + 1):
                s.blocks[(x, y, z)] = ("minecraft:air", {}, None)
    return s
