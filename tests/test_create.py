import gzip
import io
import math
import nbtlib
import numpy as np
import pytest
from structurelab import Structure, create as c, exports, requirements, sculpt


def test_copycat_multistate_blocks_get_the_multistate_entity():
    s = Structure((2, 1, 1))
    c.copycat(s, (0, 0, 0), "copycat_half_layer", "minecraft:white_concrete", {"axis": "x"})
    c.copycat(s, (1, 0, 0), "copycat_slope", "minecraft:white_concrete", {"facing": "north"})
    half, slope = s.blocks[(0, 0, 0)][2], s.blocks[(1, 0, 0)][2]
    assert half["id"] == "copycats:multistate_copycat"
    assert set(half["material_data"]) == {"positive_layers", "negative_layers"}
    assert slope["id"] == "copycats:copycat"
    assert slope["Item"]["id"] == "minecraft:white_concrete"  # a copycat without its item resets on load


def test_wheel_mount_always_writes_suspension():
    s = Structure((1, 1, 1))
    c.wheel_mount(s, (0, 0, 0), "north")
    assert int(s.blocks[(0, 0, 0)][2]["ScrollValue"]) == 10  # a missing scroll value loads as 0: no suspension
    with pytest.raises(ValueError):
        c.wheel_mount(s, (0, 0, 0), "north", suspension=0)


def test_typewriter_keys_and_link_frequencies():
    s = Structure((2, 1, 1))
    c.linked_typewriter(s, (0, 0, 0), "west", {"w": ("minecraft:lime_dye", "minecraft:iron_ingot")})
    c.redstone_link(s, (1, 0, 0), "up", ("minecraft:lime_dye", "minecraft:iron_ingot"))
    key = s.blocks[(0, 0, 0)][2]["Keys"][0]
    link = s.blocks[(1, 0, 0)][2]
    assert int(key["GLFWKey"]) == 87
    assert key["FirstItem"] == link["FrequencyFirst"] and key["SecondItem"] == link["FrequencyLast"]


def test_super_glue_box_covers_the_requested_blocks():
    s = Structure((4, 2, 3))
    c.super_glue(s, (0, 0, 0), (3, 1, 2))
    e = s.entities[0]
    pos = [float(v) for v in e["pos"]]
    lo = [pos[i] + float(e["nbt"]["From"][i]) for i in range(3)]
    hi = [pos[i] + float(e["nbt"]["To"][i]) for i in range(3)]
    assert lo == [0, 0, 0] and hi == [4, 2, 3]


def _shapes():
    return {
        "copycats:copycat_layer": [{"properties": {"facing": "up", "layers": str(n)}, "boxes": [[0, 0, 0, 1, n / 8, 1]]} for n in range(1, 9)],
        "copycats:copycat_slab": [{"properties": {"axis": "y", "type": "bottom"}, "boxes": [[0, 0, 0, 1, 0.5, 1]]}],
    }


def test_sculpt_compiles_full_half_and_two_tone_cells():
    lib = sculpt.Library.from_shapes(_shapes())
    field = np.zeros((24, 8, 8), np.int8)
    field[0:8] = 1                     # full cell: plain block
    field[8:16, 0:2] = 1               # 2/8 layer
    field[16:24, 0:4] = 1              # two-tone cell: lower half white, upper half red
    field[16:24, 4:8] = 2
    s = Structure((3, 1, 1))
    stats = sculpt.compile_field(s, lib, field, {1: "minecraft:white_concrete", 2: "minecraft:red_wool"})
    assert s.blocks[(0, 0, 0)][0] == "minecraft:white_concrete"
    assert s.blocks[(1, 0, 0)][:2] == ("copycats:copycat_layer", {"facing": "up", "layers": "2"})
    two = s.blocks[(2, 0, 0)]
    assert two[0] == "copycats:copycat_slab" and two[1]["type"] == "double"
    mats = {k: str(v["material"]["Name"]) for k, v in two[2]["material_data"].items()}
    assert mats == {"bottom": "minecraft:white_concrete", "top": "minecraft:red_wool"}
    assert stats["voxel_error"] == 0


def test_sculpt_weights_keep_linings_off_the_exterior():
    lib = sculpt.Library.from_shapes(_shapes())
    cell = np.zeros((8, 8, 8), np.int8)
    cell[:, 0:2] = 1   # exterior paint
    cell[:, 2:4] = 2   # thicker interior lining
    p = sculpt.best_for_cell(lib, cell, {1: "paint", 2: "lining"}, weights={2: 0.3})
    assert p.materials == {"*": "paint"}


def test_toolgun_blueprint_packs_sections_like_vanilla(tmp_path):
    s = Structure((3, 2, 2))
    s.set((0, 0, 0), "minecraft:stone")
    s.set((2, 1, 1), "minecraft:white_concrete")
    c.wheel_mount(s, (1, 0, 0), "north")
    src = tmp_path / "car.nbt"
    s.save(src)
    out = exports.toolgun_blueprint(src, tmp_path / "car.excraft", "Car")
    root = nbtlib.File.parse(io.BytesIO(gzip.decompress(out.read_bytes())))
    assert str(root["format"]) == "enxv_aeronautics_plot_print_v8"
    sub = root["sublevels"][0]
    assert list(sub["sublevel_id"]) == list(root["root_sublevel"])
    chunks = sub["plot"]["chunks"]
    found = {}
    for chunk in chunks.values():
        for key, section in chunk["sections"].items():
            pal = [str(p["Name"]) for p in section["block_states"]["palette"]]
            bits = max(4, math.ceil(math.log2(len(pal))))
            per = 64 // bits
            data = [int(v) & ((1 << 64) - 1) for v in section["block_states"]["data"]]
            for i in range(4096):
                idx = (data[i // per] >> ((i % per) * bits)) & ((1 << bits) - 1)
                if pal[idx] != "minecraft:air":
                    found[(i & 15, i >> 8, (i >> 4) & 15, int(key))] = pal[idx]
        assert all(str(be["id"]) == "offroad:wheel_mount" for be in chunk["block_entities"])
    assert sorted(found.values()) == ["minecraft:stone", "minecraft:white_concrete", "offroad:wheel_mount"]


def test_requirements_close_over_dependencies_and_nested_jars(tmp_path, monkeypatch):
    index = {
        "profile": "p", "key": "k", "blocks": {"offroad:wheel_mount": "offroad"}, "items": {"offroad:tire": "offroad"},
        "mods": {
            "offroad": {"version": "1", "name": "Offroad", "jar": "aero.jar", "requires": ["create", "sable"], "platform": {}},
            "create": {"version": "6", "name": "Create", "jar": "create.jar", "requires": ["flywheel"], "platform": {}},
            "flywheel": {"version": "1", "name": "Flywheel", "jar": "create.jar", "requires": [], "platform": {}},
            "sable": {"version": "2", "name": "Sable", "jar": "sable.jar", "requires": [], "platform": {}},
        },
        "jars": {"aero.jar": {"project_id": "A"}, "create.jar": {}, "sable.jar": {}},
    }
    monkeypatch.setattr(requirements.modset, "index", lambda profile=None: index)
    s = Structure((1, 1, 1))
    c.wheel_mount(s, (0, 0, 0), "north", tire="offroad:tire")
    s.save(tmp_path / "w.nbt")
    r = requirements.analyze(tmp_path / "w.nbt")
    assert r["direct_mods"] == ["offroad"]
    assert r["all_mods"] == ["create", "flywheel", "offroad", "sable"]
    assert [j["jar"] for j in r["jars"]] == ["aero.jar", "create.jar", "sable.jar"]
    assert r["unresolved"] == []
