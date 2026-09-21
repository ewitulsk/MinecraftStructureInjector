"""Procedural region algorithms for Structure Lab.

`Structure.region(id, start, end, algorithm, **params)` marks a volume
for generation; `procgen.bake(structure)` runs every declared region's
algorithm in order and verifies the result is traversable. Algorithms
are registered here by name so the set is extensible without touching
the plumbing — and the package is shared with GeoWorld's compiler,
which bakes the same layouts into known-business interiors at dataset
build time.
"""
from .registry import ALGORITHMS, algorithm, bake
from . import office_floor, supercenter_layout  # noqa: F401 — registers
