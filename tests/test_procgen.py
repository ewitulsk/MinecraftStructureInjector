"""Procedural regions + playability connectivity."""
import json

import nbtlib
import pytest
from structurelab import Structure
from procgen import bake, ALGORITHMS
from procgen.connectivity import carve_route, flood, walkable


def test_region_metadata_and_sidecar(tmp_path):
    s = Structure((20, 8, 20))
    s.region("office", (1, 1, 1), (18, 4, 18), "office_floor",
             entrance=[10, 2, 1])
    out = s.save(tmp_path / "s.nbt")
    regions = json.loads(open(out["regions_path"]).read())
    assert regions[0]["algorithm"] == "office_floor"
    assert regions[0]["params"]["entrance"] == [10, 2, 1]
    # Regions are metadata only — nothing procedural in the NBT yet.
    assert not any(str(p["Name"]) == "minecraft:gray_concrete"
                   for p in nbtlib.load(out["path"])["palette"])
    with pytest.raises(ValueError):
        s.region("office", (0, 0, 0), (1, 1, 1), "office_floor")
    with pytest.raises(ValueError):
        s.region("bad", (5, 5, 5), (1, 1, 1), "office_floor")


def test_structure_load_roundtrip(tmp_path):
    s = Structure((4, 4, 4))
    s.set((1, 1, 1), "oak_stairs", {"facing": "east", "half": "bottom"})
    s.view("v", (1, 1, 1), [{"id": "a", "yaw": 0, "pitch": 0}])
    s.region("r", (0, 0, 0), (3, 3, 3), "office_floor")
    out = s.save(tmp_path / "s.nbt")
    back = Structure.load(out["path"])
    assert back.size == (4, 4, 4)
    assert back.blocks[(1, 1, 1)][0] == "minecraft:oak_stairs"
    assert back.blocks[(1, 1, 1)][1]["facing"] == "east"
    assert back.views[0]["id"] == "v"
    assert back.regions[0]["id"] == "r"


def _frame(size, wall="stone_bricks"):
    """Slab + perimeter walls, one 2-wide opening at (door, z0)."""
    s = Structure(size)
    x1, y1, z1 = (n - 1 for n in size)
    s.fill((0, 0, 0), (x1, 0, z1), "smooth_stone")
    for x in range(x1 + 1):
        for z in range(z1 + 1):
            pass
    for x in range(x1 + 1):
        for y in (1, 2, 3):
            s.set((x, y, 0), wall)
            s.set((x, y, z1), wall)
    for z in range(z1 + 1):
        for y in (1, 2, 3):
            s.set((0, y, z), wall)
            s.set((x1, y, z), wall)
    return s


def test_office_floor_bake_and_reachability(tmp_path):
    s = _frame((30, 8, 24))
    s.set((15, 2, 0), "air"); s.set((15, 3, 0), "air")  # doorway
    s.region("office", (1, 1, 1), (28, 6, 22), "office_floor",
             entrance=[15, 2, 1])
    bake(s)
    # Cubicles exist and every corridor cell is reachable from the door.
    assert any(v[0] == "minecraft:spruce_planks" for v in s.blocks.values())
    corridor = flood(s, [(15, 2, 1)], bounds=((1, 1, 1), (28, 6, 22)))
    assert len(corridor) > 50
    cz = 12
    assert (5, 2, cz) in corridor and (25, 2, cz) in corridor


def test_supercenter_aisles_and_checkout(tmp_path):
    s = _frame((40, 10, 50))
    s.region("store", (1, 1, 1), (38, 7, 48), "supercenter_v1",
             entrance=[20, 1, 1])
    bake(s)
    # Shelf rows in the mid-field (foot level = region y0 + 1 = 2),
    # checkout band at z=11, lane open at the entrance axis.
    shelf_cells = [p for p, v in s.blocks.items()
                   if v[0] == "minecraft:white_concrete" and p[1] == 2]
    assert len(shelf_cells) > 50
    assert s.blocks[(5, 2, 11)][0] == "minecraft:light_gray_concrete"
    assert s.blocks.get((20, 2, 11), ("minecraft:air", {}, None))[0] \
        == "minecraft:air"


def test_carve_route_punches_through():
    s = Structure((12, 6, 5))
    s.fill((0, 0, 0), (11, 0, 4), "smooth_stone")
    s.fill((5, 1, 0), (5, 4, 4), "stone_bricks")
    route = carve_route(s, (2, 1, 2), (9, 1, 2), margin=3)
    assert route[0] == (2, 1, 2) and route[-1] == (9, 1, 2)
    # The wall got an opening — route is all walkable now.
    assert all(walkable(s, p) for p in route)


def test_unknown_algorithm_raises(tmp_path):
    s = Structure((4, 4, 4))
    s.region("x", (0, 0, 0), (3, 3, 3), "nonexistent")
    with pytest.raises(KeyError):
        bake(s)


def test_supercenter_playability_flood(tmp_path):
    # Every aisle cell must be reachable walking in from the door gap.
    s = _frame((40, 10, 50))
    s.set((20, 2, 0), "air"); s.set((20, 3, 0), "air")  # doorway
    s.region("store", (1, 1, 1), (38, 7, 48), "supercenter_v1",
             entrance=[20, 1, 1])
    bake(s)
    reached = flood(s, [(20, 2, 1)], bounds=((1, 1, 1), (38, 7, 48)))
    # front lane, mid-field, and back-of-store aisle all connected
    for probe in ((20, 2, 9), (20, 2, 30), (10, 2, 45), (30, 2, 45)):
        assert probe in reached, probe
    assert len(reached) > 800
