"""Query the live-registry catalog written by the lab's `catalog` RPC (see LabCatalog.java)."""
from __future__ import annotations
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def newest(path: str | Path | None = None) -> Path:
    if path:
        return Path(path)
    found = sorted(ROOT.glob("artifacts/**/structurelab/catalog/catalog-*.json"), key=lambda p: p.stat().st_mtime)
    if not found:
        raise FileNotFoundError("No catalog yet: run build_catalog against a (modded) lab first")
    return found[-1]


@lru_cache(maxsize=4)
def _load(path: str, mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load(path: str | Path | None = None) -> dict:
    p = newest(path)
    return _load(str(p), p.stat().st_mtime)


def search(query: str, namespace: str = "", limit: int = 40, path: str | Path | None = None) -> dict:
    catalog = load(path)
    q = query.lower()
    hits = {}
    for bid, info in catalog["blocks"].items():
        if namespace and not bid.startswith(namespace + ":"):
            continue
        text = " ".join([bid, info.get("name", ""), info.get("tooltip", ""), " ".join(info.get("tags", []))]).lower()
        if q in text:
            hits[bid] = info
            if len(hits) >= limit:
                break
    return {"catalog": str(newest(path)), "mod_set": catalog["mod_set"], "count": len(hits), "blocks": hits}


def block(block_id: str, path: str | Path | None = None) -> dict:
    catalog = load(path)
    if ":" not in block_id:
        block_id = "minecraft:" + block_id
    if block_id not in catalog["blocks"]:
        raise KeyError(f"{block_id} is not registered in catalog {catalog['mod_set']}")
    return catalog["blocks"][block_id]


def validate_state(block_id: str, properties: dict, path: str | Path | None = None):
    """Raise if a block or property value does not exist in the loaded mod set."""
    info = block(block_id, path)
    legal = info.get("properties", {})
    for k, v in properties.items():
        if k not in legal:
            raise ValueError(f"{block_id} has no property {k!r}; legal: {sorted(legal)}")
        if str(v).lower() not in legal[k]:
            raise ValueError(f"{block_id}.{k}={v!r} is not one of {legal[k]}")
