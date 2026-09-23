"""Sable mass properties for a Structure, from the live catalog's data-driven physics_block_properties.

Resolution follows Sable's data: a block matches files whose selector is its id or one of its tags; the highest
`priority` wins (default 1000), and an exact-id selector beats a tag at equal priority. State overrides (`layers=3`,
`type=double`) replace properties. Unmatched blocks weigh 1.0. Air weighs nothing.
"""
from __future__ import annotations
from functools import lru_cache
from . import catalog as catalog_mod


@lru_cache(maxsize=4)
def _rules(catalog_path: str):
    cat = catalog_mod.load(catalog_path)
    rules = []
    for name, data in cat["data"]["physics_block_properties"].items():
        if not isinstance(data, dict) or "selector" not in data:
            continue
        rules.append((data.get("priority", 1000), not data["selector"].startswith("#"), data))
    rules.sort(key=lambda r: (r[0], r[1]))
    return cat, rules


def block_properties(name: str, props: dict, catalog_path: str | None = None) -> dict:
    cat, rules = _rules(str(catalog_mod.newest(catalog_path)))
    info = cat["blocks"].get(name, {})
    tags = {"#" + t for t in info.get("tags", [])}
    out = {"sable:mass": 1.0}
    for _, _, rule in rules:  # ascending precedence: later matches win
        sel = rule["selector"]
        if sel == name or sel in tags:
            merged = dict(rule.get("properties", {}))
            for cond, override in rule.get("overrides", {}).items():
                key, _, value = cond.partition("=")
                if str(props.get(key, info.get("default", {}).get(key))) == value:
                    merged.update(override)
            out.update(merged)
    return out


def mass_properties(structure, catalog_path: str | None = None) -> dict:
    total = 0.0
    moment = [0.0, 0.0, 0.0]
    heavy = []
    for pos, (name, props, _) in structure.blocks.items():
        if name in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air"):
            continue
        m = float(block_properties(name, props, catalog_path).get("sable:mass", 1.0))
        total += m
        for i in range(3):
            moment[i] += m * (pos[i] + 0.5)
        heavy.append((m, pos, name))
    com = [v / total for v in moment] if total else [0, 0, 0]
    heavy.sort(reverse=True)
    return {"mass": total, "com": com, "heaviest": heavy[:12]}


def balance_z(structure, centre: float, candidates: list[tuple], ballast: str, catalog_path: str | None = None,
              tolerance: float = 0.01) -> list[tuple]:
    """Replace candidate positions (ordered, on the light side) with a heavier ballast block until the centre of
    mass is within `tolerance` of `centre` along z. Returns the positions changed."""
    changed = []
    for pos in candidates:
        offset = mass_properties(structure, catalog_path)["com"][2] - centre
        if abs(offset) <= tolerance:
            break
        previous = structure.blocks.get(pos)
        structure.set(pos, ballast)
        if abs(mass_properties(structure, catalog_path)["com"][2] - centre) < abs(offset):
            changed.append(pos)
        elif previous is None:
            del structure.blocks[pos]
        else:
            structure.blocks[pos] = previous
    return changed
