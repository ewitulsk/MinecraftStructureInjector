"""Rust (Call of Duty: Modern Warfare 2, 2009): one vanilla block per metre, built from the measured scene.

The ignored local reference grid (scripts/sample_rust_scene.py) supplies quarter-metre surface samples.
Walkable surfaces keep half-block heights (slabs), so ramps, decks and steps stay at their source elevation.
A playability pass then adds what the voxels cannot express: ladders, clear doorways, and a sealed boundary.

Coordinates: Minecraft x = source x + 16 (east), z = 50 - source y (north is -z), feet y = source z + 9.
"""
from __future__ import annotations
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
import numpy as np
from structurelab import Structure

X_OFFSET, Y_TOP, Z_OFFSET = 16, 50, 9
SIZE = (62, 34, 60)
GROUND = 3  # feet height of the yard floor (source z = -6)

TERRAIN = {'dirt_sand_01', 'dirt_sand_pebbles', 'dirt_01', 'dirt_cracked_02', 'me_ground_dirt02', 'grass_dry_rocks01',
           'ch_ground_dirt03', 'rock_cliffwall_3', 'rock_brown2', 'rock_brown4', 'rock_pebbles'}
SKIP = {'me_wire_black', 'shadowcaster', 'mtl_flag_neutral', 'mtl_styroform', 'mtl_styroform_d', 'me_riverstain2',
        'me_decal_oil_leak', 'me_oilstain', 'me_ground_dirt04_decal', 'me_ground_dirt1_decal', 'ch_factory_ruststain1',
        'mtl_light_sticks_orange_on', 'mtl_light_sticks_off', 'mtl_cellphone', 'mtl_laptop', 'mtl_antenna',
        'caves_river_water', 'water_ocean_foam_scrolling', 'water_ocean_solid_scrolling', 'lambert1'}
FOLIAGE = ('desertshrubs', 'foliage', 'hedgewall', 'brush_', 'grasstufts')

# (full block, slab or None) per material family.
FAMILIES = {
    'rust': ('brown_terracotta', 'spruce_slab'),
    'rust_light': ('terracotta', 'granite_slab'),
    'pipe': ('brown_terracotta', 'spruce_slab'),
    'concrete': ('stone', 'stone_slab'),
    'concrete_floor': ('smooth_stone', 'smooth_stone_slab'),
    'siding': ('polished_andesite', 'polished_andesite_slab'),
    'corrugated': ('tuff', 'tuff_slab'),
    'container': ('andesite', 'andesite_slab'),
    'grate': ('polished_deepslate', 'polished_deepslate_slab'),
    'wood': ('dark_oak_planks', 'dark_oak_slab'),
    'fence': ('iron_bars', None),
    'barrel': ('cauldron', None),
    'dark': ('black_concrete', None),
    'vehicle': ('gray_concrete', None),
    'vehicle_light': ('white_concrete', None),
    'tanker': ('terracotta', None),
    'case': ('green_terracotta', None),
    'rock': ('tuff', 'tuff_slab'),
    'sand': ('sand', 'smooth_sandstone_slab'),
}


def family(name: str) -> str | None:
    n = name.lower()
    if n in SKIP or n.startswith('mtl_foliage') or any(k in n for k in FOLIAGE):
        return None
    if 'chainlink' in n:
        return 'fence'
    if 'metal_rust_big' in n:
        return 'rust_light'
    if 'metal_rust' in n or 'rustybolt' in n or 'lockingbar' in n or 'fire_esc' in n:
        return 'rust'
    if 'pipes' in n or 'gas_pipes' in n:
        return 'pipe'
    if 'concretewall' in n or 'plaster' in n or 'stonewall' in n or 'barrier' in n:
        return 'concrete'
    if 'concrete' in n:
        return 'concrete_floor'
    if 'siding' in n or 'door' in n:
        return 'siding'
    if 'corrugated' in n:
        return 'corrugated'
    if 'cargocontainer' in n or 'hinge' in n:
        return 'container'
    if 'grat' in n or 'diamondplate' in n:
        return 'grate'
    if 'wood' in n or 'burnt' in n:
        return 'wood'
    if 'barrel' in n or 'propane' in n or 'gas_canister' in n or 'gas_pump' in n:
        return 'barrel'
    if 'tire' in n or 'engine' in n or 'interior_destroy' in n or 'tntbomb' in n:
        return 'dark'
    if 'trailer' in n:
        return 'tanker'
    if 'truck_cab' in n:
        return 'vehicle_light'
    if 'truck' in n or 'vehicle' in n:
        return 'vehicle'
    if 'case' in n or 'warhead' in n:
        return 'case'
    if 'rock' in n:
        return 'rock'
    return 'rust'


def column(sx, sy):
    return int(math.floor(sx)) + X_OFFSET, Y_TOP - int(math.floor(sy))


THIN = {'rust': 'spruce_fence', 'pipe': 'spruce_fence', 'rust_light': 'mangrove_fence', 'wood': 'dark_oak_fence',
        'concrete': 'andesite_wall', 'concrete_floor': 'andesite_wall', 'siding': 'iron_bars', 'corrugated': 'iron_bars',
        'container': 'iron_bars', 'grate': 'iron_bars', 'fence': 'iron_bars'}
PROPS = {'barrel', 'dark', 'vehicle', 'vehicle_light', 'tanker', 'case', 'rock'}


class Grid:
    """Classify each one-metre block from its quarter-metre source samples.

    A block whose samples cover most of one axis-plane projection is a plate: walls become full blocks and
    horizontal plates become floors at half-block precision. Anything sparser is a thin member (post, beam, rail,
    lattice) and becomes a fence-like block, so open frames stay open. Isolated specks are dropped.
    """

    def __init__(self, grid: Path):
        data = np.load(grid / 'quarter-surfaces.npz')
        sampling = json.loads((grid / 'sampling.json').read_text())
        self.names = [m['name'] for m in json.loads((grid / 'materials.json').read_text())]
        res, lo = sampling['resolution'], np.array(sampling['lo'])
        centre = data['index'] * res + lo + res / 2
        self.terrain = defaultdict(list)           # (x, z) -> ground surface heights (feet)
        self.foliage = set()
        cells = defaultdict(list)                  # (x, y, z) -> [(qx, qy, qz, family, up)]
        lowest = {}                                # (x, z) -> (lowest height above ground, top of a solid mass)
        for (sx, sy, sz), mat, up, down in zip(centre, data['material'], data['nz_max'], data['nz_min']):
            name = self.names[mat]
            x, z = column(sx, sy)
            if not (0 <= x < SIZE[0] and 0 <= z < SIZE[2]):
                continue
            feet = sz + Z_OFFSET
            if name in TERRAIN or (name.startswith('dirt') and float(up) > 0.7):
                if float(up) > 0.5:
                    self.terrain[(x, z)].append(feet + res / 2)
                continue
            above = sz + Z_OFFSET - GROUND
            fx, fy = sx - math.floor(sx), sy - math.floor(sy)
            if name != 'me_wire_black' and 0.35 < above < 30 and 0.2 <= fx <= 0.8 and 0.2 <= fy <= 0.8:
                if (x, z) not in lowest or above < lowest[(x, z)][0]:
                    lowest[(x, z)] = (above, float(up) > 0.7 and float(down) > -0.5)
            fam = family(name)
            if fam is None:
                if any(k in name.lower() for k in FOLIAGE) and feet < GROUND + 1.5:
                    self.foliage.add((x, z))
                continue
            y = int(math.floor(feet))
            q = (int((sx - math.floor(sx)) / res), int((sy - math.floor(sy)) / res), int((feet - y) / res))
            cells[(x, y, z)].append((*q, fam, float(up) > 0.7))
        # Columns where the game leaves standing room at ground level: nothing 0.35-1.8 m up in the column's centre,
        # and the first thing overhead is a ceiling or sky rather than the top of a solid mass.
        self.open_ground = {(x, z) for x in range(SIZE[0]) for z in range(SIZE[2])
                            if (x, z) not in lowest or (lowest[(x, z)][0] >= 1.8 and not lowest[(x, z)][1])}
        self.solid, self.thin, self.floors, self.walls = {}, {}, defaultdict(set), set()
        for key, samples in cells.items():
            fam = max(set(c[3] for c in samples), key=[c[3] for c in samples].count)
            top = {(a, b) for a, b, *_ in samples}
            front = {(a, c) for a, _, c, *_ in samples}
            side = {(b, c) for _, b, c, *_ in samples}
            if fam in PROPS:
                if len(samples) >= 4:
                    self.solid[key] = fam
                continue
            if len(top) >= 10 and len(top) >= max(len(front), len(side)):
                # Horizontal plate: its walkable surface, rounded to the nearest half block.
                ups = [c for _, _, c, _, u in samples if u] or [max(c for _, _, c, *_ in samples)]
                self.floors[(key[0], key[2])].add((round((key[1] + (max(ups) + 1) * res) * 2) / 2, fam))
            elif max(len(front), len(side)) >= 10:
                self.solid[key] = fam
                if max(len(front), len(side)) >= 14:
                    self.walls.add(key)
            elif len(samples) >= 3:
                self.thin[key] = fam

    def ground(self):
        """Ground surface per column, median-smoothed and rounded to half blocks."""
        raw = {k: float(np.median(v)) for k, v in self.terrain.items()}
        out = {}
        for x in range(SIZE[0]):
            for z in range(SIZE[2]):
                near = [raw[(x + dx, z + dz)] for dx in (-1, 0, 1) for dz in (-1, 0, 1) if (x + dx, z + dz) in raw]
                out[(x, z)] = round(float(np.median(near)) * 2) / 2 if near else GROUND
        return out


def voxels(s: Structure, grid: Grid):
    ground = grid.ground()
    for (x, z), h in ground.items():
        top = int(math.floor(h))
        s.fill((x, 0, z), (x, max(0, top - 1), z), 'sandstone')
        if top - 1 >= 0:
            s.set((x, top - 1, z), 'sand')
        if h - top >= 0.5:
            s.set((x, top, z), 'smooth_sandstone_slab', {'type': 'bottom'})
    for (x, z) in grid.foliage:
        h = ground[(x, z)]
        if h == int(h) and 0 < int(h) < SIZE[1]:
            s.set((x, int(h), z), 'dead_bush')
    for (x, y, z), fam in grid.thin.items():
        if y >= ground[(x, z)] and y < SIZE[1]:
            s.set((x, y, z), THIN.get(fam, 'spruce_fence'))
    for (x, y, z), fam in grid.solid.items():
        if y >= ground[(x, z)] - 0.5 and y < SIZE[1]:
            s.set((x, y, z), FAMILIES[fam][0])
    open_ground(s, grid, ground)
    for (x, z), surfaces in grid.floors.items():
        for h, fam in surfaces:
            if h <= ground[(x, z)] + 0.25:
                continue  # ground-level plates are part of the sand floor
            full, slab = FAMILIES[fam]
            slab = slab or full
            y = int(math.floor(h))
            if h - y >= 0.5:
                s.set((x, y, z), slab, {'type': 'bottom'} if slab != full else None)
            elif 0 <= y - 1 < SIZE[1]:
                below = s.blocks.get((x, y - 1, z), ('minecraft:air', {}, None))[0]
                if below == 'minecraft:air' or below.endswith('_fence') or below.endswith('_bars'):
                    s.set((x, y - 1, z), slab, {'type': 'top'} if slab != full else None)


def open_ground(s: Structure, grid: Grid, ground):
    """Clear player height wherever the game leaves the ground open (door frames, beams and edge geometry
    otherwise round into blocking cells). Complete wall plates stay: a wall on a metre grid line sits at a
    column's edge, outside the centre test, but is still a wall."""
    for (x, z) in grid.open_ground:
        base = int(math.ceil(ground[(x, z)]))
        for y in range(base, base + 2):
            if (x, y, z) in s.blocks and (x, y, z) not in grid.walls:
                s.set((x, y, z), 'air')


CONNECTING = ('iron_bars', '_fence', '_pane')
NON_SOLID = ('air', 'slab', 'stairs', 'ladder', 'bush', 'cauldron', 'trapdoor', 'door', 'chain', 'barrier', 'bars', 'fence', 'pane')


def connect(s: Structure):
    """Placement suppresses neighbour updates, so give bars, panes and fences their connections explicitly."""
    for (x, y, z), (name, props, entity) in list(s.blocks.items()):
        if not any(k in name for k in CONNECTING):
            continue
        out = dict(props)
        for side, (dx, dz) in {'north': (0, -1), 'south': (0, 1), 'east': (1, 0), 'west': (-1, 0)}.items():
            other = s.blocks.get((x + dx, y, z + dz), ('minecraft:air', {}, None))[0]
            same = any(k in other for k in CONNECTING) and (('fence' in other) == ('fence' in name))
            solid = not any(k in other for k in NON_SOLID)
            out[side] = str(same or solid).lower()
        out.setdefault('waterlogged', 'false')
        s.blocks[(x, y, z)] = (name, out, entity)


def mc(sx, sy, h=None):
    """Source metres (x, y, height above ground) -> Minecraft relative (x, feet y, z)."""
    x, z = column(sx, sy)
    return (x, None if h is None else h + GROUND, z)


def clear(s: Structure, a, b):
    lo = tuple(max(0, min(p, q)) for p, q in zip(a, b))
    hi = tuple(min(n - 1, max(p, q)) for p, q, n in zip(a, b, SIZE))
    if all(l <= h for l, h in zip(lo, hi)):
        s.fill(lo, hi, 'air')


def ladder(s: Structure, x, z, y0, y1, facing, backing='brown_terracotta'):
    """A climbable column from feet y0 to block y1, on a solid backing on the side it faces away from."""
    bx, bz = {'north': (0, 1), 'south': (0, -1), 'east': (-1, 0), 'west': (1, 0)}[facing]
    for y in range(y0, y1 + 1):
        s.set((x + bx, y, z + bz), backing)
        s.set((x, y, z), 'ladder', {'facing': facing, 'waterlogged': 'false'})


# Exhaust chute walk surface: height above ground at the centre of each source-metre row (measured), then level
# onto the tall box roof (9.0 m) and up to the landing beside the centre ladder (10.5 m).
CHUTE = {5: 1.25, 6: 1.75, 7: 2.5, 8: 3.25, 9: 4.0, 10: 4.5, 11: 4.75, 12: 5.25, 13: 6.0, 14: 6.75, 15: 7.5,
         16: 8.25, 17: 8.75, 18: 9.0, 19: 9.0, 20: 9.0, 21: 9.0, 22: 9.5, 23: 10.5}


def chute(s: Structure):
    """Two-block-wide duct whose top is a walkable run of half steps and stairs, on fence-post legs."""
    x0 = mc(12.25, 0)[0]
    previous = None
    for sy in sorted(CHUTE):
        z = Y_TOP - sy
        feet = round((CHUTE[sy] + GROUND) * 2) / 2
        if previous is not None and feet - previous > 1:
            feet = previous + 1
        top = int(math.floor(feet))
        for x in (x0, x0 + 1):
            clear(s, (x, GROUND, z), (x, top + 3, z))    # duct body only: open underneath, headroom above
            if feet - top >= 0.5:
                s.set((x, top, z), 'spruce_slab', {'type': 'bottom'})
                s.set((x, top - 1, z), 'brown_terracotta')
            elif previous is not None and feet - previous >= 1:
                s.set((x, top - 1, z), 'spruce_stairs', {'facing': 'north', 'half': 'bottom', 'shape': 'straight'})
                s.set((x, top - 2, z), 'brown_terracotta')
            else:
                s.set((x, top - 1, z), 'brown_terracotta')
            if sy % 3 == 0 and sy < 18:
                for y in range(GROUND, top - 2):
                    s.set((x, y, z), 'spruce_fence')
        previous = feet


def upper_lattice(s: Structure):
    """The open steel frame on the white box roof: 3 x 3 posts, girts, X-bracing and the chimney through it.

    Measured posts at x 17.4 / 19.4 / 21.6 and y 20.7 / 22.9 / 26.3 rising from the 10.75 m box roof to 17-20 m;
    chimney 1 m radius at (18, 23.75) from the deck to 16 m. The voxels read its rung ladders as solid plates.
    """
    xs = [mc(v, 0)[0] for v in (17.4, 19.4, 21.6)]
    zs = [mc(0, v)[2] for v in (26.3, 22.9, 20.7)]
    roof = int(round((10.75 + GROUND) * 2) / 2)
    tops = {(xs[0], zs[2]): 22, (xs[0], zs[1]): 23, (xs[1], zs[1]): 21, (xs[2], zs[1]): 21}
    clear(s, (xs[0], roof, zs[0]), (xs[2], SIZE[1] - 1, zs[2]))
    for x in xs:
        for z in zs:
            for y in range(roof, tops.get((x, z), 20) + 1):
                s.set((x, y, z), 'brown_terracotta')
    for y in (roof + 3, roof + 6):
        for z in (zs[0], zs[2]):
            line(s, (xs[0], y, z), (xs[2], y, z), 'spruce_fence')
        for x in (xs[0], xs[2]):
            line(s, (x, y, zs[0]), (x, y, zs[2]), 'spruce_fence')
    for lo, hi in ((roof, roof + 3), (roof + 3, roof + 6)):
        for z in (zs[0], zs[2]):
            for a, b in zip(xs, xs[1:]):
                line(s, (a, lo, z), (b, hi, z), 'spruce_fence'); line(s, (b, lo, z), (a, hi, z), 'spruce_fence')
        for x in (xs[0], xs[2]):
            for a, b in zip(zs, zs[1:]):
                line(s, (x, lo, a), (x, hi, b), 'spruce_fence'); line(s, (x, lo, b), (x, hi, a), 'spruce_fence')
    tank(s, 18.0, 23.75, 0.9, 6.5, 16.0, full='brown_terracotta', slab='spruce_slab')
    # Interior clip, as in the game: the frame is scenery above the box roof.
    for x in range(xs[0] + 1, xs[2]):
        for z in range(zs[0] + 1, zs[2]):
            for y in range(roof + 2, 24):
                if (x, y, z) not in s.blocks or s.blocks[(x, y, z)][0] == 'minecraft:air':
                    s.set((x, y, z), 'barrier')


def top_platform(s: Structure):
    """Sand lies on the tower top (13 m) in the game; give its walk surface the same look."""
    x0, _, z1 = mc(15.5, 24.0); x1, _, z0 = mc(19.4, 28.4)
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            for y in (14, 15):
                name = s.blocks.get((x, y, z), ('minecraft:air', {}, None))[0]
                if name.endswith('_slab') and 'sandstone' not in name:
                    s.set((x, y, z), 'smooth_sandstone_slab', dict(s.blocks[(x, y, z)][1]))
                elif name in ('minecraft:brown_terracotta', 'minecraft:terracotta'):
                    s.set((x, y, z), 'smooth_sandstone')


def tower_access(s: Structure):
    """The centre ladder: one shaft from the ground-floor maze, past the main deck, to the top platform (13 m)."""
    x, _, z = mc(15.5, 24.5)
    ladder(s, x, z, GROUND, 15, 'west')
    clear(s, (x - 1, GROUND, z), (x - 1, GROUND + 1, z))          # ground-floor approach from the west
    s.set((x - 1, 13, z), 'spruce_slab', {'type': 'bottom'})       # chute landing (10.5 m) to the ladder
    clear(s, (x - 1, 14, z), (x - 1, 16, z))


def _span(s: Structure, x, z, bottom, top, full, slab):
    """Fill a column between two feet heights, with half-block slabs at either rounded end."""
    lo, hi = round(bottom * 2) / 2, round(top * 2) / 2
    if hi <= lo or not (0 <= x < SIZE[0] and 0 <= z < SIZE[2]):
        return
    y = int(math.floor(lo))
    kind = (lambda t: {'type': t}) if 'slab' in slab else (lambda t: None)
    if lo - y >= 0.5:
        s.set((x, y, z), slab, kind('top'))
        y += 1
    while y + 1 <= hi and y < SIZE[1]:
        s.set((x, y, z), full)
        y += 1
    if hi - y >= 0.5 and y < SIZE[1]:
        s.set((x, y, z), slab, kind('bottom'))


def pipe(s: Structure, path, radius, full='terracotta', slab='granite_slab', clear_first=True):
    """A round pipe along a polyline of (source x, source y, centre height above ground).

    Each column gets the true circle's top and bottom at its distance from the axis, rounded to half blocks,
    so the cross-section reads as round and a walkable top follows the pipe's slope in half steps.
    """
    samples = []
    for (ax, ay, ah), (bx, by, bh) in zip(path, path[1:]):
        n = max(1, int(math.hypot(bx - ax, by - ay) / 0.1))
        samples += [(ax + (bx - ax) * t / n, ay + (by - ay) * t / n, ah + (bh - ah) * t / n) for t in range(n + 1)]
    columns = {}
    for sx, sy, h in samples:
        for x in range(int(sx - radius) - 1, int(sx + radius) + 2):
            for sy_ in range(int(sy - radius) - 1, int(sy + radius) + 2):
                cx, cy = x + 0.5, sy_ + 0.5
                d = math.hypot(cx - sx, cy - sy)
                if d > radius + 0.2:
                    continue
                half = math.sqrt(max(radius * radius - min(d, radius) ** 2, 0.09))
                key = column(cx, cy)
                lo, hi = h - half + GROUND, h + half + GROUND
                if key in columns:
                    lo, hi = min(lo, columns[key][0]), max(hi, columns[key][1])
                columns[key] = (lo, hi)
    for (x, z), (lo, hi) in columns.items():
        if clear_first:
            clear(s, (x, max(GROUND, int(lo)), z), (x, min(SIZE[1] - 1, int(hi) + 1), z))
        _span(s, x, z, max(lo, GROUND - 1), hi, full, slab)
    return columns


def tank(s: Structure, cx, cy, radius, bottom, top, full='terracotta', slab='granite_slab'):
    """Vertical cylinder between heights above ground (source metres)."""
    for x in range(int(cx - radius) - 1, int(cx + radius) + 2):
        for y in range(int(cy - radius) - 1, int(cy + radius) + 2):
            if math.hypot(x + 0.5 - cx, y + 0.5 - cy) <= radius + 0.15:
                mx, mz = column(x + 0.5, y + 0.5)
                clear(s, (mx, GROUND + int(bottom), mz), (mx, min(SIZE[1] - 1, GROUND + int(top) + 1), mz))
                _span(s, mx, mz, bottom + GROUND, top + GROUND, full, slab)


def line(s: Structure, a, b, block):
    """Blocks along a straight 3D line between Minecraft positions."""
    n = max(abs(b[i] - a[i]) for i in range(3))
    for t in range(int(math.ceil(n)) + 1):
        p = tuple(int(round(a[i] + (b[i] - a[i]) * t / max(n, 1))) for i in range(3))
        if all(0 <= p[i] < SIZE[i] for i in range(3)):
            s.set(p, block)


def derrick(s: Structure):
    """The NW oil derrick: four tapering legs, horizontal girts and X-bracing, drill string and crown block.

    Measured: 4.5 m square base on the 3 m platform at (-1.5, 39), 1.2 m square at 19.5 m, crown to 26 m.
    Barriers inside the frame keep it unclimbable, as the game's clip does.
    """
    cx, cy = -1.5, 39.0
    base, top, h0, h1 = 2.25, 0.6, 3.0, 19.5
    x0, _, z0 = mc(cx - base, cy - base); x1, _, z1 = mc(cx + base, cy + base)
    clear(s, (min(x0, x1) - 1, GROUND + int(h0), min(z0, z1) - 1), (max(x0, x1) + 1, SIZE[1] - 1, max(z0, z1) + 1))

    def corner(h, sx, sy):
        w = base + (top - base) * (h - h0) / (h1 - h0)
        x, _, z = mc(cx + sx * w, cy + sy * w)
        return x, GROUND + h, z
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for sx, sy in corners:
        line(s, corner(h0, sx, sy), corner(h1, sx, sy), 'spruce_fence')
    girts = [h0 + 0.5, 7.0, 11.0, 15.0, h1]
    for lo, hi in zip(girts, girts[1:]):
        for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
            line(s, corner(hi, ax, ay), corner(hi, bx, by), 'spruce_fence')
            line(s, corner(lo, ax, ay), corner(hi, bx, by), 'spruce_fence')
            line(s, corner(lo, bx, by), corner(hi, ax, ay), 'spruce_fence')
    px, _, pz = mc(cx, cy)
    for y in range(GROUND + int(h0), GROUND + 26):
        s.set((px, y, pz), 'chain', {'axis': 'y', 'waterlogged': 'false'})
    s.fill((px - 1, GROUND + 20, pz - 1), (px + 1, GROUND + 21, pz + 1), 'brown_terracotta')
    s.set((px, GROUND + 22, pz), 'spruce_fence')
    # Interior clip: the frame is scenery, not a route.
    for y in range(GROUND + int(h0) + 2, GROUND + 22):
        w = base + (top - base) * (y - GROUND - h0) / (h1 - h0)
        a, _, c = mc(cx - w + 0.6, cy - w + 0.6); b, _, d = mc(cx + w - 0.6, cy + w - 0.6)
        for x in range(min(a, b), max(a, b) + 1):
            for z in range(min(c, d), max(c, d) + 1):
                if (x, y, z) not in s.blocks or s.blocks[(x, y, z)][0] == 'minecraft:air':
                    s.set((x, y, z), 'barrier')


# Perimeter, measured from the chain-link fence (source metres). North of x = 10 the pipeline is the boundary.
FENCE_WEST, FENCE_EAST, FENCE_SOUTH, FENCE_NORTH = -13, 42, -6, 46
PIPE_BOUNDARY_Y = 47


def boundary(s: Structure):
    """A visible 3 m chain-link fence with posts, and invisible barrier walls above it to the build ceiling.

    Call Of Duty seals this map with clip above its fences and along the pipeline; the barriers do the same, so
    a player on a rooftop or prop next to the fence cannot jump out, while the fence line stays clearly visible.
    """
    west, _, north = mc(FENCE_WEST, FENCE_NORTH)
    east, _, south = mc(FENCE_EAST, FENCE_SOUTH)
    _, _, pipe_north = mc(0, PIPE_BOUNDARY_Y)
    ring = [(x, south) for x in range(west, east + 1)] + [(x, north) for x in range(mc(10, 0)[0], east + 1)]
    ring += [(west, z) for z in range(pipe_north, south + 1)] + [(east, z) for z in range(north, south + 1)]
    ring += [(x, pipe_north) for x in range(west, mc(10, 0)[0] + 1)]
    ring += [(mc(10, 0)[0], z) for z in range(pipe_north, north + 1)]
    for i, (x, z) in enumerate(sorted(set(ring))):
        post = (x + z) % 4 == 0
        top = GROUND + 3
        for y in range(GROUND, top):
            here = s.blocks.get((x, y, z), ('minecraft:air', {}, None))[0]
            if here == 'minecraft:air' or 'fence' in here or 'bars' in here or 'bush' in here:
                s.set((x, y, z), 'spruce_fence' if post else 'iron_bars')
        for y in range(top, SIZE[1]):
            here = s.blocks.get((x, y, z), ('minecraft:air', {}, None))[0]
            if here == 'minecraft:air' or 'fence' in here or 'bars' in here:
                s.set((x, y, z), 'barrier')


def slab_along(s: Structure, a, b, width, lo, hi, full, slab=None, clear_box=True):
    """A box of given width swept along a source-metre segment, between heights above ground."""
    ax, ay = a; bx, by = b
    length = math.hypot(bx - ax, by - ay); ux, uy = (bx - ax) / length, (by - ay) / length
    for x in range(int(min(ax, bx) - width) - 1, int(max(ax, bx) + width) + 2):
        for y in range(int(min(ay, by) - width) - 1, int(max(ay, by) + width) + 2):
            px, py = x + 0.5 - ax, y + 0.5 - ay
            t, d = px * ux + py * uy, abs(-px * uy + py * ux)
            if -0.3 <= t <= length + 0.3 and d <= width / 2 + 0.2:
                mx, mz = column(x + 0.5, y + 0.5)
                if clear_box:
                    clear(s, (mx, GROUND, mz), (mx, GROUND + int(math.ceil(hi)) + 1, mz))
                _span(s, mx, mz, lo + GROUND, hi + GROUND, full, slab or full)


def vehicles(s: Structure):
    """The burnt-out tanker (SW) and pickup (W), which the voxels flatten into blobs."""
    # Tanker: orange tank on a black chassis, white cab at the south-east end.
    slab_along(s, (-9.0, 5.0), (-2.6, -1.2), 2.4, 0.0, 0.9, 'black_concrete', 'blackstone_slab')
    pipe(s, [(-8.8, 4.8, 1.9), (-3.9, -0.2, 1.9)], 1.1, full='orange_terracotta', slab='cut_red_sandstone_slab')
    slab_along(s, (-3.6, -0.8), (-1.2, -3.0), 2.4, 0.0, 2.5, 'white_concrete', 'smooth_quartz_slab')
    slab_along(s, (-1.9, -2.3), (-1.2, -3.0), 2.4, 1.5, 2.5, 'black_stained_glass', None, clear_box=False)
    # Pickup: grey body, cab and engine at the north-west end, open bed to the south-east.
    slab_along(s, (-8.3, 14.9), (-5.3, 11.0), 2.2, 0.0, 1.0, 'gray_concrete', 'andesite_slab')
    slab_along(s, (-8.3, 14.9), (-6.9, 13.1), 2.2, 1.0, 1.75, 'gray_concrete', 'andesite_slab', clear_box=False)


def set_pieces(s: Structure):
    # Northern pipeline: 3 m diameter, centre 3.5 m up, bending south at x 2-10 and sinking into the sand east of x 21.
    pipe(s, [(-17, 45.75, 3.5), (2, 45.75, 3.5), (6, 43.25, 3.5), (10, 42.25, 3.5), (12, 42.0, 3.5), (20, 42.0, 3.5),
             (22, 41.9, 3.0), (26, 41.8, 2.0), (30, 41.75, 1.25), (36, 41.75, -0.25), (37.6, 41.75, -0.6)], 1.5)
    # Broken section outside the east fence.
    pipe(s, [(42.6, 42.0, 3.5), (46, 42.0, 3.5)], 1.5)
    # Connecting pipe from the pipeline up to the tower's east deck (2.2 m diameter, top 5.75 m).
    pipe(s, [(24.5, 41.2, 2.9), (24.5, 38.5, 3.9), (24.5, 35.0, 4.65), (24.5, 23.0, 4.65)], 1.1)
    # Four storage tanks on the SE frame.
    for cx, cy in [(30.75, 3.75), (35.75, 3.75), (30.75, -0.25), (35.75, -0.25)]:
        tank(s, cx, cy, 1.85, 0.0, 7.0)
    derrick(s)
    vehicles(s)
    upper_lattice(s)
    top_platform(s)
    chute(s)
    tower_access(s)


# Review stations: Minecraft feet positions, each verified standable with analyze_reachability.
STATIONS = [
    ('south_gate', (22, 3, 49), 'South fence and yard'), ('sw_tanker', (18, 3, 40), 'Burnt tanker'),
    ('west_pickup', (14, 3, 33), 'Pickup and west fence'), ('west_container', (13, 3, 24), 'West container'),
    ('nw_derrick_ground', (20, 3, 16), 'Derrick base'), ('north_pipe', (30, 3, 12), 'North pipeline spawn'),
    ('ne_building', (42, 3, 22), 'North-east building'), ('east_container', (50, 3, 30), 'East container'),
    ('se_tanks', (42, 3, 44), 'Storage tanks'), ('s_shack', (32, 3, 45), 'South shack'),
    ('tower_maze', (30, 3, 26), 'Tower ground floor and ladder'), ('chute_mid', (29, 8, 38), 'Exhaust chute'),
    ('chute_landing', (29, 14.5, 26), 'Chute landing'), ('deck_west', (31, 10, 23), 'Middle platform, west'),
    ('deck_east', (37, 9, 22), 'Middle platform, east'), ('tower_top', (33, 16, 23), 'Top of the tower'),
    ('fuel_platform', (26, 7.5, 29), 'Fuel tank platform'), ('pipeline_w', (16, 8, 4), 'Pipeline, west'),
    ('connect_pipe', (40, 9, 16), 'Connecting pipe'), ('derrick_floor', (15, 6, 11), 'Derrick floor'),
]


def views(s: Structure):
    for name, (x, y, z), label in STATIONS:
        s.view(name, (x + 0.5, y, z + 0.5), [dict(id=d, yaw=yaw, pitch=8, fov=80) for d, yaw in
                                            (('north', 180), ('east', -90), ('south', 0), ('west', 90))],
               label=label, spawn=name == 'south_gate')
    target = (30, 8, 28)
    for name, pos in [('aerial_sw', (-12, 36, 72)), ('aerial_ne', (72, 36, -12)), ('aerial_se', (74, 30, 72)),
                      ('aerial_nw', (-14, 30, -14)), ('overhead', (30.5, 70, 29.5))]:
        angle = {'id': 'survey', **s.look_at(pos, target), 'fov': 70}
        if name == 'overhead':
            angle = {'id': 'survey', 'yaw': 180, 'pitch': 90, 'fov': 60}
        s.view(name, pos, [angle], label=name.replace('_', ' ').title())


def build(grid: Path, revision: int = 1) -> Structure:
    s = Structure(SIZE)
    voxels(s, Grid(grid))
    set_pieces(s)
    s.remove_floating(min_keep=40, ignore=('minecraft:air', 'minecraft:barrier'))
    boundary(s)
    connect(s)
    views(s)
    return s


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--grid', type=Path, default=Path('artifacts/rust/reference-grid'))
    p.add_argument('--output', type=Path, required=True, help='Output .nbt path')
    p.add_argument('--revision', type=int, default=1)
    a = p.parse_args()
    s = build(a.grid, a.revision)
    print(json.dumps(s.save(a.output)), len(s.blocks), 'blocks')
