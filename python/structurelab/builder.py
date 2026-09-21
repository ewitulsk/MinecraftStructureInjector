"""Sparse authoring, explicit air, typed block entities, and camera metadata."""
from __future__ import annotations
import json
import math
import gzip
import struct
from pathlib import Path
from typing import Any
import nbtlib as nbt

DATA_VERSION = 3955  # Minecraft Java 1.21.1


class Structure:
    def __init__(self, size: tuple[int, int, int]):
        if len(size) != 3 or any(type(n) is not int or n < 1 or n > 1024 for n in size):
            raise ValueError("Dimensions must be integers between 1 and 1024")
        self.size = tuple(size)
        self.blocks: dict[tuple[int, int, int], tuple[str, dict, nbt.Compound | None]] = {}
        self.views: list[dict] = []
        # Procedural volumes: authored bounds + algorithm name, baked by
        # procgen.bake before submit. Saved to a .regions.json sidecar so
        # the NBT stays vanilla-clean without marker blocks.
        self.regions: list[dict] = []

    def set(self, pos, block: str, properties: dict | None = None, block_entity: nbt.Compound | None = None):
        pos = tuple(pos)
        if len(pos) != 3 or any(type(p) is not int or not 0 <= p < n for p, n in zip(pos, self.size)):
            raise ValueError(f"Block position {pos} is outside {self.size}")
        if ":" not in block:
            block = "minecraft:" + block
        self.blocks[pos] = (block, {k: str(v).lower() for k, v in (properties or {}).items()}, block_entity)
        return self

    def fill(self, start, end, block: str, properties: dict | None = None):
        if any(a > b for a, b in zip(start, end)):
            raise ValueError("Fill endpoints must be ascending")
        for x in range(start[0], end[0] + 1):
            for y in range(start[1], end[1] + 1):
                for z in range(start[2], end[2] + 1):
                    self.set((x, y, z), block, properties)
        return self

    def room(self, start, end, wall="oak_planks", floor="spruce_planks", roof="oak_planks"):
        self.fill(start, end, wall)
        self.fill((start[0]+1, start[1]+1, start[2]+1), (end[0]-1, end[1]-1, end[2]-1), "air")
        self.fill(start, (end[0], start[1], end[2]), floor)
        self.fill((start[0], end[1], start[2]), end, roof)
        return self

    @staticmethod
    def look_at(position, target, eye_height=1.62):
        dx, dy, dz = (target[i] - position[i] for i in range(3))
        dy -= eye_height
        return {"yaw": math.degrees(math.atan2(-dx, dz)), "pitch": -math.degrees(math.atan2(dy, math.hypot(dx, dz)))}

    def view(self, id: str, position, angles: list[dict], *, label=None, spawn=False, eye_height=1.62, pad=None):
        if any(v["id"] == id for v in self.views):
            raise ValueError(f"Duplicate view ID: {id}")
        view = dict(id=id, label=label or id, position=list(position), angles=angles, spawn=spawn, eye_height=eye_height)
        if pad is None:
            self.views.append(view)
        else:
            self.set(pad, "structurelab:view_pad", block_entity=nbt.Compound({
                "id": nbt.String("structurelab:view_pad"),
                "view": nbt.Compound({"json": nbt.String(json.dumps(view))}),
            }))
        return self

    def region(self, id: str, start, end, algorithm: str, **params):
        """Declare a procedural volume: [start, end] (inclusive xyz) filled
        by `algorithm` at bake time. Params carry through verbatim.

        Unlike view pads, regions are pure metadata — nothing lands in the
        exported NBT, so a one-off structure can mix authored frame and
        generated volumes without a marker-block dependency in GeoWorld.
        """
        start, end = tuple(start), tuple(end)
        if any(a > b for a, b in zip(start, end)):
            raise ValueError("Region endpoints must be ascending")
        for p in (start, end):
            if any(not 0 <= v < n for v, n in zip(p, self.size)):
                raise ValueError(f"Region {id} corner {p} outside {self.size}")
        if any(r["id"] == id for r in self.regions):
            raise ValueError(f"Duplicate region ID: {id}")
        self.regions.append({"id": id, "start": list(start), "end": list(end),
                             "algorithm": algorithm, "params": params})
        return self

    def save(self, path: str | Path) -> dict[str, str]:
        path = Path(path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        if len(self.blocks)>1_000_000:
            raise ValueError("At most 1,000,000 explicit blocks")
        palette, indices = [], {}
        for name, props, entity in self.blocks.values():
            key = (name, tuple(sorted(props.items())))
            if key not in indices:
                indices[key] = len(palette)
                state = nbt.Compound({"Name": nbt.String(name)})
                if props:
                    state["Properties"] = nbt.Compound({k: nbt.String(v) for k, v in props.items()})
                palette.append(state)
        # Stream NBT records rather than allocating a second giant Python NBT object tree.
        def header(kind, name):
            name=name.encode("utf-8")
            return bytes([kind])+struct.pack(">H",len(name))+name
        temporary=path.with_suffix(path.suffix+".tmp")
        with temporary.open("wb") as raw, gzip.GzipFile(filename="",mode="wb",fileobj=raw,mtime=0) as out:
            out.write(header(10,""))
            out.write(header(3,"DataVersion")+struct.pack(">i",DATA_VERSION))
            out.write(header(9,"size")+b"\x03"+struct.pack(">iiii",3,*self.size))
            out.write(header(9,"palette")+b"\x0a"+struct.pack(">i",len(palette)))
            for state in palette: state.write(out)
            out.write(header(9,"blocks")+b"\x0a"+struct.pack(">i",len(self.blocks)))
            for pos,(name,props,entity) in sorted(self.blocks.items()):
                out.write(header(9,"pos")+b"\x03"+struct.pack(">iiii",3,*pos))
                out.write(header(3,"state")+struct.pack(">i",indices[(name,tuple(sorted(props.items())))]))
                if entity is not None:
                    out.write(header(10,"nbt"));entity.write(out)
                out.write(b"\x00")
            out.write(header(9,"entities")+b"\x0a"+struct.pack(">i",0)+b"\x00")
        temporary.replace(path)
        views = path.with_suffix(".views.json")
        views.write_text(json.dumps(self.views, indent=2), encoding="utf-8")
        regions = path.with_suffix(".regions.json")
        regions.write_text(json.dumps(self.regions, indent=2), encoding="utf-8")
        return {"path": str(path), "views_path": str(views),
                "regions_path": str(regions)}

    @classmethod
    def load(cls, path: str | Path) -> "Structure":
        """Round-trip a saved structure NBT back into a Structure.

        Palette entries keep their Properties; block entities are preserved
        so lab markers (view pads) survive a bake cycle. Region and view
        sidecars are picked up when present.
        """
        path = Path(path)
        data = nbt.load(path)
        s = cls(tuple(int(v) for v in data["size"]))
        palette = data["palette"]
        for record in data["blocks"]:
            pos = tuple(int(v) for v in record["pos"])
            state = palette[int(record["state"])]
            props = {k: str(v) for k, v in state.get("Properties", {}).items()} \
                if "Properties" in state else {}
            entity = record.get("nbt")
            s.blocks[pos] = (str(state["Name"]), props, entity)
        views = path.with_suffix(".views.json")
        if views.exists():
            s.views = json.loads(views.read_text(encoding="utf-8"))
        regions = path.with_suffix(".regions.json")
        if regions.exists():
            s.regions = json.loads(regions.read_text(encoding="utf-8"))
        return s
