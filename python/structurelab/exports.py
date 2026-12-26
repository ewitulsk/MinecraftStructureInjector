"""Export a structure as the two delivery formats for Create physics vehicles.

create_schematic  plain Create schematic (.nbt): world blocks + glue entities. A schematicannon prints it in survival;
                  the player then assembles it with the Physics Assembler (glue selects the blocks).
toolgun_blueprint Create Aeronautics Toolgun blueprint (.excraft): the raw Sable plot format the Toolgun saves; it
                  prints as a physics body (/aerotoolgun print_blueprint, or the survival Portable Structure Printer).
"""
from __future__ import annotations
import gzip
import io
import math
import shutil
import uuid as uuidlib
from pathlib import Path
import nbtlib as nbt

DATA_VERSION = 3955


def _load(path) -> nbt.Compound:
    raw = Path(path).read_bytes()
    return nbt.File.parse(io.BytesIO(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw))


def _save(tag: nbt.Compound, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    nbt.File(tag).write(buf)
    path.write_bytes(gzip.compress(buf.getvalue(), mtime=0))
    return path


def _uuid_tag(u: uuidlib.UUID) -> nbt.IntArray:
    v = u.int
    parts = [(v >> s) & 0xFFFFFFFF for s in (96, 64, 32, 0)]
    return nbt.IntArray([p - (1 << 32) if p >= 1 << 31 else p for p in parts])


def create_schematic(source, output) -> Path:
    """The structure file already is a Create schematic; copy it (with glue entities and assembler)."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output)
    return output


# ------------------------------------------------------------------ Toolgun (.excraft)

def _pack_states(indices: list[int], palette_size: int) -> nbt.LongArray:
    """Vanilla 1.21 paletted container packing: entries never span two longs."""
    bits = max(4, math.ceil(math.log2(palette_size))) if palette_size > 1 else 4
    per = 64 // bits
    longs = []
    for i in range(0, 4096, per):
        v = 0
        for j, idx in enumerate(indices[i:i + per]):
            v |= idx << (j * bits)
        longs.append(v - (1 << 64) if v >= 1 << 63 else v)
    return nbt.LongArray(longs)


def toolgun_blueprint(source, output, name: str, plot_centre=(1032, 128, 1032), log_size: int = 7,
                      min_build_height: int = -64) -> Path:
    """Write a Toolgun `.excraft` holding the structure as one physics body.

    Blocks go into a Sable plot laid out like the Toolgun's own importer: the build is centred on plot block
    `plot_centre`; chunk keys are ChunkPos.asLong of plot-local chunk coordinates; section keys are
    (y - min_build_height) >> 4; block-entity positions are plot-local x/z and absolute y.
    """
    template = _load(source)
    sx, sy, sz = (int(v) for v in template["size"])
    ox = plot_centre[0] - sx // 2
    oy = plot_centre[1]
    oz = plot_centre[2] - sz // 2
    palette = template["palette"]
    sections: dict = {}
    block_entities: dict = {}
    for b in template["blocks"]:
        x, y, z = (int(v) for v in b["pos"])
        state = palette[int(b["state"])]
        if str(state["Name"]) in ("minecraft:air", "structurelab:view_pad"):
            continue
        px, py, pz = ox + x, oy + y, oz + z
        cx, cz, sec = px >> 4, pz >> 4, (py - min_build_height) >> 4
        sections.setdefault((cx, cz), {}).setdefault(sec, {})[(px & 15, py & 15, pz & 15)] = state
        if "nbt" in b:
            be = nbt.Compound(b["nbt"])
            be["x"], be["y"], be["z"] = nbt.Int(px), nbt.Int(py), nbt.Int(pz)
            block_entities.setdefault((cx, cz), []).append(be)
    air = nbt.Compound({"Name": nbt.String("minecraft:air")})
    chunks = nbt.Compound()
    for (cx, cz), secs in sections.items():
        sec_tag = nbt.Compound()
        for sec, blocks in secs.items():
            pal, keys, idx = [air], {"minecraft:air": 0}, [0] * 4096
            for (lx, ly, lz), state in blocks.items():
                key = str(state["Name"]) + str(sorted(state.get("Properties", {}).items()))
                if key not in keys:
                    keys[key] = len(pal)
                    pal.append(state)
                idx[(ly << 8) | (lz << 4) | lx] = keys[key]
            sec_tag[str(sec)] = nbt.Compound({
                "block_states": nbt.Compound({"palette": nbt.List[nbt.Compound](pal), "data": _pack_states(idx, len(pal))}),
                "SkyLight": nbt.ByteArray([-1] * 2048),
            })
        key = (cx & 0xFFFFFFFF) | ((cz & 0xFFFFFFFF) << 32)
        key = key - (1 << 64) if key >= 1 << 63 else key
        chunks[str(key)] = nbt.Compound({
            "sections": sec_tag, "isLightOn": nbt.Byte(1),
            "block_entities": nbt.List[nbt.Compound](block_entities.get((cx, cz), [])),
            "block_ticks": nbt.List[nbt.Compound](), "fluid_ticks": nbt.List[nbt.Compound](), "heightmaps": nbt.Compound(),
        })
    plot = nbt.Compound({"plot_x": nbt.Int(0), "plot_z": nbt.Int(0), "log_size": nbt.Int(log_size),
                         "biome": nbt.String("minecraft:plains"), "data_version": nbt.Int(1), "isLightOn": nbt.Byte(1),
                         "chunks": chunks})
    sub_id = uuidlib.uuid4()
    vec = lambda *v: nbt.Compound({k: nbt.Double(c) for k, c in zip("xyz", v)})
    sub = nbt.Compound({
        "sublevel_id": _uuid_tag(sub_id), "name": nbt.String(name), "plot": plot,
        "runtime_contraptions": nbt.List[nbt.Compound](),
        "relative_position": vec(0, 0, 0),
        "relative_orientation": nbt.Compound({"x": nbt.Double(0), "y": nbt.Double(0), "z": nbt.Double(0), "w": nbt.Double(1)}),
        "relative_rotation_offset": vec(0, 0, 0),
        "local_anchor": vec(ox + sx / 2, oy, oz + sz / 2), "local_anchor_space": nbt.String("saved_plot_local_v1"),
        "AstDisableStructureCollision": nbt.Byte(0),
        "AST_AdditionalMaterialItems": nbt.List[nbt.Compound](),
    })
    root = nbt.Compound({
        "format": nbt.String("enxv_aeronautics_plot_print_v8"), "name": nbt.String(name),
        "root_sublevel": _uuid_tag(sub_id),
        "root_orientation": nbt.Compound({"x": nbt.Double(0), "y": nbt.Double(0), "z": nbt.Double(0), "w": nbt.Double(1)}),
        "root_rotation_offset": vec(0, 0, 0),
        "source_min_build_height": nbt.Int(min_build_height),
        "sublevels": nbt.List[nbt.Compound]([sub]),
    })
    return _save(root, output)
