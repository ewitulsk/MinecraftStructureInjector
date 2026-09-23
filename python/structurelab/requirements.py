"""Minimum mod set for a structure file (.nbt, Sable sub_levels .nbt, or Toolgun .excraft).

Every namespaced id in the file counts: palette block names, block-entity ids, entity ids, and item ids nested in
NBT (tires on wheel mounts, redstone-link frequency items, copycat materials, fuel). Each id resolves to the mod that
defines it (by the jar's assets, falling back to its namespace), then the set is closed over required dependencies.
"""
from __future__ import annotations
import gzip
import json
import re
from collections import defaultdict
from pathlib import Path
import nbtlib
from . import modset

ID = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+$")
# NBT keys whose string values are registry ids; other strings (names, UUIDs, JSON text) are ignored.
ID_KEYS = {"Name", "id", "Item", "item", "Block", "block", "type", "material", "Material", "fluid", "FluidName"}


def _walk(tag, found: dict, key: str = "", path: str = ""):
    if isinstance(tag, nbtlib.Compound):
        for k, v in tag.items():
            _walk(v, found, k, f"{path}/{k}")
    elif isinstance(tag, nbtlib.List):
        for i, v in enumerate(tag):
            _walk(v, found, key, path)
    elif isinstance(tag, nbtlib.String):
        s = str(tag)
        if key in ID_KEYS and ID.match(s):
            found.setdefault(s, set()).add(path)


def ids_in(path: str | Path) -> dict[str, set[str]]:
    path = Path(path)
    raw = path.read_bytes()
    data = nbtlib.File.parse(__import__("io").BytesIO(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw))
    found: dict[str, set[str]] = {}
    _walk(data, found)
    return found


def analyze(path: str | Path, profile: str | Path | None = None) -> dict:
    idx = modset.index(profile)
    ids = ids_in(path)
    provided = idx["mods"]
    reasons: dict[str, set[str]] = defaultdict(set)
    unknown = []
    for rid, where in sorted(ids.items()):
        ns = rid.split(":")[0]
        if ns == "minecraft" and rid not in idx["blocks"] and rid not in idx["items"]:
            continue
        owner = idx["blocks"].get(rid) or idx["items"].get(rid) or (ns if ns in provided else None)
        if owner == "minecraft" or owner in modset.PLATFORM:
            continue
        if owner is None:
            unknown.append(rid)
            continue
        reasons[owner].add(rid)
    # The file format itself can need a mod: Toolgun blueprints are only readable by the Toolgun.
    if Path(path).suffix == ".excraft":
        reasons["create_aeronautics_toolgun"].add("format:.excraft")
    required = set(reasons)
    stack = list(required)
    while stack:
        mid = stack.pop()
        for dep in provided.get(mid, {}).get("requires", []):
            if dep not in modset.PLATFORM and dep not in required:
                required.add(dep)
                stack.append(dep)
    jars: dict[str, dict] = {}
    for mid in sorted(required):
        info = provided.get(mid)
        if info is None:
            unknown.append(mid)
            continue
        jar = jars.setdefault(info["jar"], {"jar": info["jar"], "mods": [], **{k: v for k, v in idx["jars"].get(info["jar"], {}).items() if k != "size"}})
        jar["mods"].append({"id": mid, "version": info["version"], "name": info["name"],
                            "direct": mid in reasons, "uses": sorted(reasons.get(mid, []))[:12],
                            "uses_count": len(reasons.get(mid, []))})
    platform = {}
    for mid in required:
        for k, v in provided.get(mid, {}).get("platform", {}).items():
            platform.setdefault(k, set()).add(v)
    return {
        "file": str(Path(path).resolve()),
        "profile": idx["profile"],
        "direct_mods": sorted(reasons),
        "all_mods": sorted(required),
        "jars": sorted(jars.values(), key=lambda j: j["jar"]),
        "platform": {k: sorted(v) for k, v in platform.items()},
        "unresolved": sorted(set(unknown)),
    }


def write(path: str | Path, output: str | Path | None = None, profile=None) -> Path:
    result = analyze(path, profile)
    output = Path(output or Path(path).with_name(Path(path).name + ".requirements.json"))
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return output
