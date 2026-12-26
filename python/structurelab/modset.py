"""Index a launcher profile's mods: which jar provides which mod id, what each requires, and which registry ids
(blocks, items) each jar's assets define. Nested (jar-in-jar) mods are attributed to the outer jar a player installs.

The index is cached next to the profile's mods folder contents hash, so it rebuilds whenever the modlist changes.
"""
from __future__ import annotations
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import tomllib
import zipfile
from pathlib import Path

DEFAULT_PROFILE = Path(os.environ.get("APPDATA", "~")) / "ModrinthApp/profiles/1.21.1 Testbed"
CACHE = Path(__file__).resolve().parents[2] / "artifacts" / "modsets"
PLATFORM = {"minecraft", "neoforge", "forge", "java", "fml", "javafml"}


def _toml(data: bytes) -> dict:
    text = data.decode("utf-8", "replace")
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        # Some mods ship ${file.jarVersion}-style placeholders or trailing junk; keep what parses line by line.
        cleaned = "\n".join(l for l in text.splitlines() if not re.match(r"\s*\w+\s*=\s*\$\{", l))
        try:
            return tomllib.loads(cleaned)
        except tomllib.TOMLDecodeError:
            return {}


def _scan_jar(data: bytes, name: str, outer: str, out: dict, depth: int = 0):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return
    names = z.namelist()
    manifest = {}
    if "META-INF/MANIFEST.MF" in names:
        for line in z.read("META-INF/MANIFEST.MF").decode("utf-8", "replace").splitlines():
            if ": " in line:
                k, v = line.split(": ", 1)
                manifest[k.strip()] = v.strip()
    meta = _toml(z.read("META-INF/neoforge.mods.toml")) if "META-INF/neoforge.mods.toml" in names else {}
    blocks = sorted(n[len("assets/"):-5].replace("/blockstates/", ":") for n in names
                    if re.fullmatch(r"assets/[^/]+/blockstates/[^/]+\.json", n))
    items = sorted({n[len("assets/"):-5].replace("/models/item/", ":") for n in names
                    if re.fullmatch(r"assets/[^/]+/models/item/[^/]+\.json", n)}
                   | {n[len("assets/"):-5].replace("/items/", ":") for n in names
                      if re.fullmatch(r"assets/[^/]+/items/[^/]+\.json", n)})
    for mod in meta.get("mods", []):
        mid = mod.get("modId")
        if not mid:
            continue
        version = str(mod.get("version", ""))
        if "${" in version:
            version = manifest.get("Implementation-Version", version)
        deps = []
        for dep in meta.get("dependencies", {}).get(mid, []) if isinstance(meta.get("dependencies"), dict) else []:
            kind = str(dep.get("type", "required" if dep.get("mandatory", True) else "optional")).lower()
            deps.append({"id": dep.get("modId"), "type": kind, "range": dep.get("versionRange", "")})
        out["mods"].setdefault(mid, {"version": version, "name": mod.get("displayName", mid), "jar": outer,
                                     "nested": name if name != outer else None, "requires": [], "optional": []})
        entry = out["mods"][mid]
        entry["requires"] = sorted({d["id"] for d in deps if d["type"] == "required" and d["id"]} - {mid})
        entry["optional"] = sorted({d["id"] for d in deps if d["type"] == "optional" and d["id"]})
        entry["platform"] = {d["id"]: d["range"] for d in deps if d["id"] in PLATFORM}
    primary = meta.get("mods", [{}])[0].get("modId") if meta.get("mods") else None
    for b in blocks:
        out["blocks"].setdefault(b, primary or b.split(":")[0])
    for i in items:
        out["items"].setdefault(i, primary or i.split(":")[0])
    if depth < 3:
        for n in names:
            if n.endswith(".jar") and (n.startswith("META-INF/jarjar/") or n.startswith("META-INF/jars/")):
                _scan_jar(z.read(n), n.rsplit("/", 1)[-1], outer, out, depth + 1)


def _modrinth(profile: Path, sha1s: set[str]) -> dict:
    """Modrinth project/version ids per jar sha1, read from a read-only copy of the launcher database."""
    db = profile.parents[1] / "app.db"
    if not db.exists():
        return {}
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "app.db"
        shutil.copyfile(db, copy)
        con = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
        try:
            rows = con.execute("select f.sha1, e.project_id, e.version_id from instance_files f "
                               "join instance_content_entries e on e.file_id = f.id where e.project_id is not null").fetchall()
        finally:
            con.close()
    return {sha: {"project_id": project, "version_id": version} for sha, project, version in rows if sha in sha1s}


def index(profile: Path | str | None = None, refresh: bool = False) -> dict:
    profile = Path(profile or DEFAULT_PROFILE)
    jars = sorted((profile / "mods").glob("*.jar"))
    key = hashlib.sha256("|".join(f"{j.name}:{j.stat().st_size}" for j in jars).encode()).hexdigest()[:16]
    cache = CACHE / f"modset-{key}.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    out = {"profile": str(profile), "key": key, "mods": {}, "blocks": {}, "items": {}, "jars": {}}
    for jar in jars:
        data = jar.read_bytes()
        _scan_jar(data, jar.name, jar.name, out)
        out["jars"][jar.name] = {"size": jar.stat().st_size, "sha1": hashlib.sha1(data).hexdigest()}
    try:
        modrinth = _modrinth(profile, {j["sha1"] for j in out["jars"].values()})
        for j in out["jars"].values():
            j.update(modrinth.get(j["sha1"], {}))
    except Exception as exc:  # the launcher may change its schema; ids are optional
        out["modrinth_error"] = str(exc)
    CACHE.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out
