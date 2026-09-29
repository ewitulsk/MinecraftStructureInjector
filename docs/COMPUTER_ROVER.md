# Portable computer rover — local prototype

The [implementation plan](../../EvansComputerMod/docs/portable-computer-plan.md) defines the release milestones and the boundary between a restarted controller and an exact execution snapshot.

`examples/computer_rover.py` authors a small four-wheel rover. Its terminal NBT contains `drive.py`, the writable disk image, a powered-on flag and `python drive.py` as its startup command. An external ECM link interface supplies the radio peripheral. The controller waits for that peripheral, transmits on diamond/emerald, stops for 12 seconds and drives for 4 seconds repeatedly. A Create link receiver controls the clutch. A 64-RPM creative motor supplies torque for this lab demonstration; a survival design needs a fuelled motor/engine.

The lab proves cold placement and Sable assembly with zero manual terminal interactions. Body motion is measured, not inferred from a powered block. Stop intervals include normal vehicle coasting before rest. The controller restarts its loop on cold boot; the timer phase is not checkpointed.

## Local branches

- EvansComputerMod: `feature/portable-computer-images`, based on `feature/peripheral-modules`.
- MinecraftStructureInjector: `feature/computer-vehicle-demo`, based on `create-vehicles`.
- Nothing is pushed. Existing unrelated untracked folders in StructureInjector are left alone.

## Reproduce

Build the locally modified ECM jar for 1.21.1. The lab uses the optional Wasmtime sidecar for Python performance; both jars belong only in the isolated lab's mods folder. Keep your normal launcher profile unchanged.

```powershell
# From D:\MinecraftMods\EvansComputerMod
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21.0.11'
.\gradlew.bat :1.21.1:jar --console=plain

# From D:\MinecraftMods\MinecraftStructureInjector
.\.venv\Scripts\python.exe scripts/launch_hidden.py --scenario lab --mods modded `
  --profile artifacts/lab-modded --directory artifacts/computer-rover-lab `
  --extra-mods D:/MinecraftMods/EvansComputerMod/versions/1.21.1/build/libs `
  --extra-mods D:/MinecraftMods/EvansComputerMod/evanscomputermod-wasmtime/build-mc1.21.1/libs
$env:STRUCTURELAB_CONNECTION = 'D:\MinecraftMods\MinecraftStructureInjector\artifacts\computer-rover-lab\structurelab\connection.json'
.\.venv\Scripts\python.exe scripts/verify_computer_rover.py
```

The cached `artifacts/lab-modded` mod set is used because the earlier launcher-profile path is unavailable on this machine. A different installation can use its actual profile path. It must include Create, Aeronautics/Sable and the Offroad/Simulated vehicle blocks. The sidecar jar already exists locally; if missing, build `:evanscomputermod-wasmtime:jar -PmcVersion=1.21.1` in ECM.

## Verification and artifacts

- `artifacts/computer-rover/computer_rover.nbt`: portable vanilla structure / Create schematic, including the computer program and glue.
- `artifacts/computer-rover/computer_rover.zip`: datapack with `data/ecm_demo/structure/computer_rover.nbt`; place using `/place template ecm_demo:computer_rover ~ ~ ~`. Mod blocks still require their mods. Structure placement does not itself assemble a Sable body.
- `artifacts/computer-rover/computer_rover.excraft`: generated Aeronautics Toolgun blueprint. Native blueprint printing remains a separate release acceptance test.
- `artifacts/computer-rover/rover.png`: real in-game screenshot.
- `motion.json`: body poses, radio outputs, clutch states and stop/drive measurements.
- `portable-checks.json`: copied UUIDs fork into separate disks; an off computer stays off; an idle computer starts without running the program; an 83,200-byte binary survives placement. The restart check verifies identities and an independently edited disk file remain intact across server shutdown/startup.
- Create's native safe-NBT filter retains disk/boot fields and the external interface's configuration. Dropped terminal UUID/binding are intentional; physics-assembler `IsPrimary` is runtime state. A survival schematicannon playthrough is still required before claiming full survival compatibility.

Targeted tests: `tests/test_computer.py` covers image authoring, power intent, path/size validation and the assembly helper's selection before physics starts. ECM's `PortableDiskImageTest` covers binary files, nested/empty directories, independent caches, deletions, malformed/truncated ZIPs, traversal and expansion limits.

The image format is v1 ZIP in an NBT byte array, capped at 4096 entries, 8 MiB expanded and 2 MiB ZIP. Base64 is only an internal Java/Python convenience. This avoids the 65,535-byte NBT string limit. No cached disk image is sent in terminal client update tags.

Remaining production work includes automatic capture of existing shell jobs, application checkpoints, world-scoped storage and persisted identity claims, efficient snapshots, rotation/mirroring coverage and module material accounting for survival printing. Arbitrary Python/WASM stacks and external socket sessions are not frozen into this prototype.
