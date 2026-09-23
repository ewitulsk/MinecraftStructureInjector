"""Compile a sculpted voxel model into Copycats+ blocks.

Model a build as a material field at 1/8-block resolution (8 x 8 x 8 voxels per block; 0 is air), then `compile_field`
picks, for every block cell, the copycat shape and materials that best reproduce that cell. Shapes come from the live
game (`block_shapes` RPC) so the library always matches the installed Copycats+ version.

Multi-material cells use Copycats+ multistate blocks: a double slab (two halves), half layers (two stacks) or a byte
(eight octants), each part with its own material. Fully solid single-material cells become plain blocks.
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from . import create as c

R = 8  # voxels per block edge
ROOT = Path(__file__).resolve().parents[2]

# Blocks and part names of the Copycats+ multistate family (part name -> voxel mask builder).
_OCT = {f"{v}_{ns}{ew}": (v, ns, ew) for v in ("top", "bottom") for ns in ("north", "south") for ew in ("east", "west")}


def _mask_from_boxes(boxes) -> np.ndarray:
    m = np.zeros((R, R, R), bool)
    for x0, y0, z0, x1, y1, z1 in boxes:
        lo = [int(round(max(0.0, v) * R)) for v in (x0, y0, z0)]
        hi = [int(round(min(1.0, v) * R)) for v in (x1, y1, z1)]
        if all(h > l for l, h in zip(lo, hi)):
            m[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]] = True
    return m


def _octant(v, ns, ew) -> np.ndarray:
    m = np.zeros((R, R, R), bool)
    h = R // 2
    xs = slice(h, R) if ew == "east" else slice(0, h)
    ys = slice(h, R) if v == "top" else slice(0, h)
    zs = slice(0, h) if ns == "north" else slice(h, R)
    m[xs, ys, zs] = True
    return m


@dataclass
class Candidate:
    block: str
    props: dict
    mask: np.ndarray                      # occupied voxels
    parts: dict[str, np.ndarray] | None   # multistate part masks (None = single material)
    cost: float = 0.0                     # tie-break: prefer simpler blocks
    bits: int = 0


@dataclass
class Library:
    single: list[Candidate] = field(default_factory=list)
    multi: list[Candidate] = field(default_factory=list)

    @classmethod
    def from_shapes(cls, shapes: dict, exclude: set[str] = frozenset()) -> "Library":
        lib = cls()
        seen = {}
        simple = {"copycats:copycat_layer": 0.0, "copycats:copycat_slab": 0.0, "copycats:copycat_slope": 0.05,
                  "copycats:copycat_vertical_step": 0.05, "copycats:copycat_slice": 0.1, "copycats:copycat_vertical_slice": 0.1,
                  "copycats:copycat_corner_slice": 0.15, "copycats:copycat_stairs": 0.1, "copycats:copycat_vertical_stairs": 0.1,
                  "copycats:copycat_slope_layer": 0.1, "copycats:copycat_vertical_slope": 0.05, "copycats:copycat_beam": 0.1,
                  "copycats:copycat_half_layer": 0.2, "copycats:copycat_byte": 0.25, "copycats:copycat_board": 0.3}
        for block, states in shapes.items():
            if block in exclude or block not in simple:
                continue
            for st in states:
                props = {k: v for k, v in st["properties"].items() if k != "waterlogged"}
                mask = _mask_from_boxes(st["boxes"])
                if not mask.any():
                    continue
                key = mask.tobytes()
                cand = Candidate(block, props, mask, None, simple[block])
                if key not in seen or seen[key].cost > cand.cost:
                    seen[key] = cand
        lib.single = list(seen.values())
        # Multistate: double slabs (2 halves) and full bytes (8 octants) cover two-tone surfaces and trims.
        for axis in "xyz":
            a = "xyz".index(axis)
            lo = np.zeros((R, R, R), bool); idx = [slice(None)] * 3; idx[a] = slice(0, R // 2); lo[tuple(idx)] = True
            lib.multi.append(Candidate("copycats:copycat_slab", {"axis": axis, "type": "double"}, np.ones((R, R, R), bool),
                                       {"bottom": lo, "top": ~lo}, 0.1))
        lib.multi.append(Candidate("copycats:copycat_byte", {k: "true" for k in _OCT}, np.ones((R, R, R), bool),
                                   {k: _octant(*v) for k, v in _OCT.items()}, 0.3))
        for cand in lib.single + lib.multi:
            cand.bits = int.from_bytes(np.packbits(cand.mask.ravel()).tobytes(), "big")
        return lib

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Library":
        path = Path(path or ROOT / "artifacts" / "copycat_shapes.json")
        return cls.from_shapes(json.loads(path.read_text()))


def _bits(mask: np.ndarray) -> int:
    return int.from_bytes(np.packbits(mask.ravel()).tobytes(), "big")


@dataclass
class Placement:
    pos: tuple
    block: str
    props: dict
    materials: dict           # part -> material ('*' for single)
    error: int


def best_for_cell(lib: Library, cell: np.ndarray, materials: dict[int, str], solid_full: bool = True,
                  max_error: int | None = None, weights: dict[int, float] | None = None) -> Placement | None:
    """cell: (8,8,8) int material ids (0 = air). Returns the best block for the cell, or None to leave it empty.

    weights scale how strongly each material claims a single-material cell (e.g. an exterior paint of 1.0 beats an
    interior lining of 0.3 on a thin wall, so linings never show on the outside).
    """
    occ = cell > 0
    n = int(occ.sum())
    if n == 0:
        return None
    ids, counts = np.unique(cell[occ], return_counts=True)
    occ_bits = _bits(occ)
    best = None
    # Single-material candidates: shape error + voxels of the minority materials.
    w = weights or {}
    majority = int(ids[np.argmax([k * w.get(int(i), 1.0) for i, k in zip(ids, counts)])])
    counts_major = int(counts[list(ids).index(majority)])
    minority = n - counts_major
    for cand in lib.single:
        err = (occ_bits ^ cand.bits).bit_count() + minority
        score = err + cand.cost
        if best is None or score < best[0]:
            best = (score, err, cand, {"*": materials[majority]})
    if n == R ** 3 and len(ids) == 1 and solid_full:
        return Placement(None, materials[majority], {}, {"*": materials[majority]}, 0)
    empty_err = n
    if len(ids) > 1:
        for cand in lib.multi:
            mats, err = {}, (occ_bits ^ cand.bits).bit_count()
            for part, pm in cand.parts.items():
                sub = cell[pm & occ]
                if sub.size == 0:
                    mats[part] = None
                    continue
                v, k = np.unique(sub, return_counts=True)
                mats[part] = materials[int(v[np.argmax(k)])]
                err += int(sub.size - k.max())
            # Empty parts of a full multistate block are solid material too: count them as shape error.
            err += sum(int(pm.sum()) for part, pm in cand.parts.items() if mats[part] is None)
            for part in mats:
                if mats[part] is None:
                    mats[part] = materials[majority]
            score = err + cand.cost
            if score < best[0]:
                best = (score, err, cand, mats)
    score, err, cand, mats = best
    if err >= empty_err:
        return None
    if max_error is not None and err > max_error:
        return None
    return Placement(None, cand.block, cand.props, mats, err)


def compile_field(s, lib: Library, field: np.ndarray, materials: dict[int, str], origin=(0, 0, 0),
                  reserved: set = frozenset(), solid_full: bool = True, weights: dict[int, float] | None = None) -> dict:
    """Write the best copycat (or plain) block for every non-reserved cell of `field` into Structure `s`.

    field has shape (X*8, Y*8, Z*8). origin offsets cells into the structure. Returns error statistics.
    """
    X, Y, Z = (d // R for d in field.shape)
    total_err = placed = 0
    worst = []
    for cx in range(X):
        for cy in range(Y):
            for cz in range(Z):
                pos = (origin[0] + cx, origin[1] + cy, origin[2] + cz)
                if pos in reserved:
                    continue
                cell = field[cx * R:(cx + 1) * R, cy * R:(cy + 1) * R, cz * R:(cz + 1) * R]
                p = best_for_cell(lib, cell, materials, solid_full, weights=weights)
                if p is None:
                    continue
                placed += 1
                total_err += p.error
                worst.append((p.error, pos, p.block))
                if p.block.startswith("copycats:") and "*" in p.materials:
                    c.copycat(s, pos, p.block, p.materials["*"], p.props)
                elif p.block.startswith("copycats:"):
                    c.copycat_parts(s, pos, p.block, p.materials, p.props)
                else:
                    s.set(pos, p.block)
    worst.sort(reverse=True)
    return {"cells": placed, "voxel_error": total_err, "worst": worst[:10]}
