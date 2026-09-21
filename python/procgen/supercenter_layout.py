"""supercenter_v1: big-box interior — shelf aisles + checkout band.

Lab-side twin of the GeoWorld compiler's zone layout: the algorithm
works in an entrance-anchored frame where `front` is the region face
nearest `params["entrance"]` (default -z face center). Aisles run
parallel to the front wall; a checkout band sits ~11m inside; the rear
is left open (stockroom/air) so the circulation spine stays clear.

Params (all optional):
    entrance:   [x,y,z] standable position on the entrance face.
    shelf:      shelf block (default white_concrete).
    accent:     stock strip block (default gray_concrete).
    checkout:   counter block (default light_gray_concrete).
"""
from __future__ import annotations

from .registry import algorithm


@algorithm("supercenter_v1")
def run(s, region, rng):
    start, end = region["start"], region["end"]
    params = region.get("params", {})
    x0, y0, z0 = (int(v) for v in start)
    x1, y1, z1 = (int(v) for v in end)
    shelf = params.get("shelf", "white_concrete")
    accent = params.get("accent", "gray_concrete")
    counter = params.get("checkout", "light_gray_concrete")

    foot = y0 + 1
    entrance = params.get("entrance")
    door_x = int(entrance[0]) if entrance else (x0 + x1) // 2

    # Region floor row is the cover slab (same convention as
    # office_floor): polished concrete under everything.
    floor = params.get("floor", "smooth_stone")
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            s.set((x, y0, z), floor)

    # Front service band: a 3-deep open lane along the whole front, then
    # a checkout counter row 10m in with a 2-wide break at the entrance
    # axis so players walk straight through to the aisles.
    band_z = z0 + 10
    for x in range(x0 + 1, x1):
        if abs(x - door_x) <= 2:
            continue
        s.set((x, foot, band_z), counter)
        s.set((x, foot + 1, band_z), "gray_concrete")

    # Shelf aisles: 3-tall double units every 4 z-rows starting 14m in,
    # skipping a 4-wide cross aisle at mid-x for the circulation spine.
    mid_x = (x0 + x1) // 2
    for z in range(z0 + 14, z1 - 2, 4):
        for x in range(x0 + 1, x1 - 1):
            if abs(x - mid_x) <= 2 or abs(x - door_x) <= 2:
                continue  # spine + entrance lane stay open
            s.set((x, foot, z), shelf)
            s.set((x, foot + 1, z), accent if x % 2 == 0 else shelf)
            s.set((x, foot + 2, z), shelf)
            s.set((x, foot, z + 1), shelf)
            s.set((x, foot + 1, z + 1), accent if x % 2 else shelf)
            s.set((x, foot + 2, z + 1), shelf)
    return s
