"""Scaffold a tiny schematic-compat mod for an addon whose block entities lose configuration in Create schematics.

1. In a modded lab (launch_hidden.py --mods modded), place a sample of the addon's blocks with non-default
   settings and run the `schematic_fidelity` tool; save its JSON.
2. Run this script with that report. It copies the Transmission & Linkage compat mod as a template, renames it and
   writes schematic_keys.json from the lost keys (review it: drop runtime state such as linked positions, sub-level
   UUIDs, cached "Effective*" values, inventories).
3. Build it (gradlew build) and verify: relaunch the lab with --extra-mods <mod>/build/libs and re-run fidelity.

    python scripts/new_compat_mod.py --mod-id cbc_schematic_compat --name "CBC Schematic Compat" \
        --addon createbigcannons --report artifacts/cbc_fidelity.json
"""
from __future__ import annotations
import argparse
import json
import re
import shutil
from pathlib import Path

COMPAT_ROOT = Path(r"D:\MinecraftMods\CreateCompatMods")
TEMPLATE = COMPAT_ROOT / "tl-schematic-compat"
RUNTIME = re.compile(r"^(Linked|Link|Hinge.*SubLevel|.*SubLevel|Effective|Speed$|Network|Source$|NeedsSpeedUpdate|Inventory|Items$|CurrentUser|LastKnownPosition)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mod-id", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--addon", required=True, help="mod id of the addon being fixed")
    ap.add_argument("--report", type=Path, required=True, help="schematic_fidelity JSON (blocks -> lost_keys)")
    ap.add_argument("--catalog", type=Path, help="catalog JSON to map blocks to block entity types (default: newest)")
    ap.add_argument("--root", type=Path, default=COMPAT_ROOT, help="folder that receives the new mod project")
    args = ap.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", args.mod_id):
        raise SystemExit("mod id must be lowercase letters, digits and underscores")
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
    from structurelab import catalog
    cat = catalog.load(args.catalog)
    report = json.loads(args.report.read_text())
    keys: dict[str, set[str]] = {}
    for block, info in report["blocks"].items():
        be = cat["blocks"].get(block, {}).get("block_entity", {}).get("type")
        lost = [k for k in info["lost_keys"] if not RUNTIME.match(k)]
        if be and lost:
            keys.setdefault(be, set()).update(lost)
    if not keys:
        raise SystemExit("The report shows no configuration loss; no compat mod needed")
    target = args.root / args.mod_id.replace("_", "-")
    if target.exists():
        raise SystemExit(f"{target} already exists")
    shutil.copytree(TEMPLATE, target, ignore=shutil.ignore_patterns(".gradle", "build", "run", ".git"))
    package = args.mod_id.replace("_", "")
    old_java = target / "src/main/java/dev/structurelab/compat/tl"
    new_java = target / "src/main/java/dev/structurelab/compat" / package
    shutil.move(str(old_java), str(new_java))
    for path in [new_java / "SchematicKeysCompat.java", target / "src/main/resources/META-INF/neoforge.mods.toml",
                 target / "build.gradle", target / "settings.gradle"]:
        text = path.read_text(encoding="utf-8")
        text = (text.replace("dev.structurelab.compat.tl", f"dev.structurelab.compat.{package}")
                    .replace("tl_schematic_compat", args.mod_id).replace("tl-schematic-compat", args.mod_id.replace("_", "-"))
                    .replace("Transmission & Linkage Schematic Compat", args.name)
                    .replace("aeronautics_utility_objects", args.addon))
        path.write_text(text, encoding="utf-8")
    toml = target / "src/main/resources/META-INF/neoforge.mods.toml"
    text = toml.read_text(encoding="utf-8")
    text = re.sub(r"description = '''.*?'''", f"description = '''Keeps {args.addon} block entity configuration when a Create schematic is printed.'''", text, flags=re.S)
    toml.write_text(text, encoding="utf-8")
    table = {"_comment": f"Generated from {args.report.name}; review before release."}
    table.update({be: sorted(v) for be, v in sorted(keys.items())})
    (target / "src/main/resources/schematic_keys.json").write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    (target / "README.md").write_text(f"# {args.name}\n\nGenerated with Structure Lab's scripts/new_compat_mod.py. Keeps these block entity keys in Create schematics:\n\n"
                                      + "".join(f"- `{be}`: {', '.join(sorted(v))}\n" for be, v in sorted(keys.items())), encoding="utf-8")
    print(json.dumps({"mod": str(target), "keys": {k: sorted(v) for k, v in keys.items()}}, indent=2))


if __name__ == "__main__":
    main()
