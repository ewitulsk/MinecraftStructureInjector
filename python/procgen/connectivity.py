"""Playability: reachability flood-fills + minimal-cost route carving.

Generalized from the raid build's raid_access.py — a walkable cell is one
where a 0.6x1.8 player body fits: feet and head air, floor solid (not
air, not water). `flood` answers "what can a player reach from here";
`carve_route` repairs a broken link the same way the raid fixes did
(openings where possible, stairs when climbing is required).
"""
from __future__ import annotations

import heapq
from collections import deque

AIR = "minecraft:air"


def block_name(structure, pos) -> str:
    return structure.blocks.get(tuple(pos), (AIR, {}, None))[0]


def _step_up(name: str) -> bool:
    """True if the block is stand-on-able at half height (stairs/slabs)."""
    return "_stairs" in name or name.endswith("_slab")


def walkable(structure, pos) -> bool:
    """True if a player can stand at `pos` (feet y, x/z column).

    A stair at the feet position is footing, not obstruction — the
    player's auto-step climbs it. Likewise a stair under the feet is a
    valid floor.
    """
    x, y, z = pos
    feet = block_name(structure, (x, y, z))
    floor = block_name(structure, (x, y - 1, z))
    if feet == AIR:
        if floor == AIR or "water" in floor:
            return False
        return block_name(structure, (x, y + 1, z)) == AIR
    if _step_up(feet):
        # standing on the stair's raised half — head clearance shifted up
        return (block_name(structure, (x, y + 1, z)) == AIR
                and block_name(structure, (x, y + 2, z)) == AIR)
    return False


def flood(structure, seeds, bounds=None) -> set:
    """All walkable positions reachable from `seeds` (4-dir + 1-step)."""
    if isinstance(seeds, tuple):
        seeds = [seeds]
    seen = set()
    queue = deque()
    for seed in seeds:
        seed = tuple(seed)
        if walkable(structure, seed) and seed not in seen:
            seen.add(seed)
            queue.append(seed)
    while queue:
        x, y, z = queue.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for dy in (-1, 0, 1):
                q = (x + dx, y + dy, z + dz)
                if q in seen or not walkable(structure, q):
                    continue
                if bounds is not None and not _inside(q, bounds):
                    continue
                seen.add(q)
                queue.append(q)
    return seen


def unreachable_cells(structure, seeds, cells, bounds=None) -> list:
    """Cells (standable positions) not reachable from `seeds`."""
    reached = flood(structure, seeds, bounds)
    return [c for c in cells if tuple(c) not in reached]


def carve_route(structure, start, end, margin: int = 10):
    """A*-carve a guaranteed 2-high route between two points in place.

    Mirrors raid_access: openings are cheap, walls costly, water
    forbidden, vertical moves prefer continuing direction (no hairpins).
    Sets smooth_stone floors where the route crosses void and
    stone_brick_stairs on climbs. Returns the route point list.
    """
    low = [max(1, min(start[i], end[i]) - (margin if i != 1 else 2))
           for i in range(3)]
    high = [min(structure.size[i] - 2, max(start[i], end[i]) + margin)
            for i in range(3)]

    def heuristic(p):
        return sum(abs(v - w) for v, w in zip(p, end))

    def cost(p):
        x, y, z = p
        floor = block_name(structure, (x, y - 1, z))
        body = [block_name(structure, (x, y + h, z)) for h in (0, 1)]
        return (1
                + sum(35 if b != AIR else 0 for b in body)
                + (20 if floor == AIR else 0)
                + (150 if "water" in floor or any("water" in b for b in body)
                   else 0))

    queue = [(heuristic(start), 0, start)]
    distance = {start: 0}
    previous = {}
    while queue:
        _, score, p = heapq.heappop(queue)
        if score != distance[p]:
            continue
        if p == end:
            break
        x, y, z = p
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for dy in (-1, 0, 1):
                q = (x + dx, y + dy, z + dz)
                if any(not low[i] <= q[i] <= high[i] for i in range(3)):
                    continue
                if dy and p in previous:
                    last = previous[p]
                    if p[1] != last[1] and (dx, dz) != (
                            p[0] - last[0], p[2] - last[2]):
                        continue
                candidate = score + cost(q) + abs(dy) * 3
                if candidate < distance.get(q, float("inf")):
                    distance[q] = candidate
                    previous[q] = p
                    heapq.heappush(queue, (candidate + heuristic(q),
                                           candidate, q))
    if end not in distance:
        raise ValueError(f"No route found: {start} -> {end}")
    route = [end]
    while route[-1] != start:
        route.append(previous[route[-1]])
    route.reverse()
    for x, y, z in route:
        if block_name(structure, (x, y - 1, z)) == AIR:
            structure.set((x, y - 1, z), "smooth_stone")
        structure.set((x, y, z), "air")
        structure.set((x, y + 1, z), "air")
    for p, q in zip(route, route[1:]):
        if p[1] == q[1]:
            continue
        lower, higher = (p, q) if p[1] < q[1] else (q, p)
        dx, dz = higher[0] - lower[0], higher[2] - lower[2]
        facing = {(1, 0): "east", (-1, 0): "west",
                  (0, 1): "south", (0, -1): "north"}[(dx, dz)]
        structure.set((higher[0], higher[1] - 1, higher[2]),
                      "stone_brick_stairs",
                      {"facing": facing, "half": "bottom",
                       "shape": "straight", "waterlogged": "false"})
        structure.set((lower[0], lower[1] + 2, lower[2]), "air")
    return route


def _inside(p, bounds):
    (lo, hi) = bounds
    return all(lo[i] <= p[i] <= hi[i] for i in range(3))
