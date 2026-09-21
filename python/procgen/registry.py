"""Region algorithm registry + bake orchestration."""
from __future__ import annotations

import random

# name -> fn(structure, region, rng). Region is the dict from
# Structure.region(): {id, start, end, algorithm, params}.
ALGORITHMS: dict[str, object] = {}


def algorithm(name: str):
    def wrap(fn):
        ALGORITHMS[name] = fn
        return fn
    return wrap


def bake(structure, seed: int = 0):
    """Run every declared region's algorithm in declaration order.

    Regions bake in place — later regions see earlier ones' blocks, so
    declare dependencies last (e.g. an upstairs room after its stairs).
    """
    rng = random.Random(seed)
    for region in structure.regions:
        fn = ALGORITHMS.get(region["algorithm"])
        if fn is None:
            raise KeyError(
                f"Unknown region algorithm '{region['algorithm']}' "
                f"(region '{region['id']}'); registered: {sorted(ALGORITHMS)}")
        fn(structure, region, rng)
    return structure
