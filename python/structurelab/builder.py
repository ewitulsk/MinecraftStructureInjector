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
        self.entities: list[nbt.Compound] = []

    def set(self, pos, block: str, properties: dict | None = None, block_entity: nbt.Compound | None = None):
        pos = tuple(pos)
        if len(pos) != 3 or any(type(p) is not int or not 0 <= p < n for p, n in zip(pos, self.size)):
            raise ValueError(f"Block position {pos} is outside {self.size}")
        if ":" not in block:
            block = "minecraft:" + block
        self.blocks[pos] = (block, {k: str(v).lower() for k, v in (properties or {}).items()}, block_entity)
        return self

    def entity(self, pos, entity: nbt.Compound):
        """Add a template entity (Create glue, item frames, ...) at a structure-relative position.

        `entity` must carry its registry `id`. Position is written both as `pos` and inside the entity's own `Pos`.
        """
        x, y, z = (float(v) for v in pos)
        if not all(-1 <= v <= n + 1 for v, n in zip((x, y, z), self.size)):
            raise ValueError(f"Entity position {pos} is outside {self.size}")
        if "id" not in entity:
            raise ValueError("Entity NBT needs an id")
        body = nbt.Compound(entity)
        body["Pos"] = nbt.List[nbt.Double]([nbt.Double(x), nbt.Double(y), nbt.Double(z)])
        self.entities.append(nbt.Compound({
            "pos": nbt.List[nbt.Double]([nbt.Double(x), nbt.Double(y), nbt.Double(z)]),
            "blockPos": nbt.List[nbt.Int]([nbt.Int(math.floor(x)), nbt.Int(math.floor(y)), nbt.Int(math.floor(z))]),
            "nbt": body,
        }))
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

    def remove_floating(self, min_keep: int = 40, ground_y: int = 0, ignore=("minecraft:air",)) -> int:
        """Delete small clusters of blocks that neither reach the ground layer nor belong to a large structure.

        Clusters use 26-connectivity, so diagonal lattices and bracing stay connected. Useful after converting a
        scene to voxels, where fragments of props and trims otherwise hang in mid-air. Returns the number removed.
        """
        solid = {p for p, (name, _, _) in self.blocks.items() if name not in ignore}
        seen: set = set()
        removed = 0
        for start in solid:
            if start in seen:
                continue
            component, stack, grounded = [], [start], False
            seen.add(start)
            while stack:
                x, y, z = p = stack.pop()
                component.append(p)
                grounded |= y <= ground_y
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            q = (x + dx, y + dy, z + dz)
                            if q in solid and q not in seen:
                                seen.add(q)
                                stack.append(q)
            if not grounded and len(component) < min_keep:
                for p in component:
                    del self.blocks[p]
                removed += len(component)
        return removed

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
            out.write(header(9,"entities")+b"\x0a"+struct.pack(">i",len(self.entities)))
            for e in self.entities: e.write(out)
            out.write(b"\x00")
        temporary.replace(path)
        views = path.with_suffix(".views.json")
        views.write_text(json.dumps(self.views, indent=2), encoding="utf-8")
        return {"path": str(path), "views_path": str(views)}
