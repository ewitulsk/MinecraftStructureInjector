# Portable computer rover

The local `feature/computer-vehicle-demo` branch demonstrates phases 2–4 of EvansComputerMod's portable images. Use the companion local ECM branch `feature/portable-computer-images` and its Wasmtime sidecar on Minecraft 1.21.1 / Create 6.0.10 / Aero 1.3.2 / Sable 2.0.5.

`examples/computer_rover.py` builds four wheels, a creative motor, a clutch, an ECM terminal and an external Create radio interface. The embedded `drive.py` stops for 12 seconds and drives for four seconds. Its checkpoint stores phase, remaining duration and transition count. No terminal interaction or host-file installation is needed after placement.

Generate a new authored schematic:

```powershell
.\.venv\Scripts\python.exe examples/computer_rover.py --output artifacts/computer-rover/computer_rover.nbt
```

The `structurelab.computer.terminal` helper accepts embedded byte/string files, `powered`, `startup`, `boot_service` and `facing`. It authors a portable disk image without a fixed UUID. A normal first boot can use `startup='python drive.py'`; a captured running computer uses its kernel manifest automatically. Set `boot_service=True` only for a command that should start again when no saved jobs remain.

## Local demo outputs

These files are generated under `artifacts/computer-rover/`, which is intentionally ignored by Git:

- `computer_rover.nbt`: authored schematic with the embedded controller and initial startup command.
- `computer_rover_captured.nbt`: captured running controller and checkpoint; its authored startup command is blank.
- `computer_rover.excraft`: captured Aero Toolgun blueprint, also with blank startup.
- `rover-demo.png`: real rendered game screenshot of the printed rover.
- `motion.json`, `toolgun.json`: radio state and measured body movement during drive/stop intervals.
- `portable-checks.json`: independent copied disks, binary data, off/idle state and completed one-time commands after restart.
- `checkpoints.json`, `checkpoint-failure.json`, `readiness.json`: cold checkpoint replay, rejected busy save hook and delayed replay while the required radio interface is missing.
- `pipeline.json`: actual WASI piping and quoted output redirection after manifest replay, with saved working directory/environment and completed-job removal.
- `cannon.json`, `native-create.json`, `transforms.json`: native survival materials, creative placement/contraption lifecycle and all 12 rotation/mirror combinations.
- `physics.json`, `physics-restart.json`: native physics assembly/disassembly retains a hot instance; server restart retains the computer identity, one worker and controller checkpoint acknowledgements.
- `binary-mismatch.json`: a previously captured kernel image is rejected visibly when its bundled kernel hash differs.

The captured Toolgun test measured approximately 0.97–1.36 blocks per sampled drive second, with settled stop movement below 0.001 blocks per sample. The direct-assembly receipt independently demonstrates stronger drive intervals. The motor supplies power; computer radio output controls the clutch.

## Reproduce acceptance checks

Launch an isolated hidden lab with both locally built ECM jars, then set `STRUCTURELAB_CONNECTION` to its `structurelab/connection.json`. The scripts mutate only the isolated lab world. Run them serially because they replace fixtures or physics bodies:

```powershell
.\.venv\Scripts\python.exe scripts/verify_native_cannon.py
.\.venv\Scripts\python.exe scripts/verify_native_create.py
.\.venv\Scripts\python.exe scripts/verify_native_structures.py
.\.venv\Scripts\python.exe scripts/verify_portable_computers.py
# Restart the same lab, then:
.\.venv\Scripts\python.exe scripts/verify_portable_computers.py --reload
.\.venv\Scripts\python.exe scripts/verify_computer_checkpoints.py
.\.venv\Scripts\python.exe scripts/verify_computer_pipeline.py
.\.venv\Scripts\python.exe scripts/verify_checkpoint_failure.py
.\.venv\Scripts\python.exe scripts/verify_computer_physics.py
.\.venv\Scripts\python.exe scripts/verify_computer_rover.py
.\.venv\Scripts\python.exe scripts/verify_computer_toolgun.py
.\.venv\Scripts\python.exe scripts/verify_computer_readiness.py
.\.venv\Scripts\python.exe scripts/verify_computer_restart.py
# That script shuts down the lab; relaunch the same directory, then:
.\.venv\Scripts\python.exe scripts/verify_computer_restart.py --reload
```

Build and use the same bundled WASM binaries throughout a restart test. Their hashes deliberately reject old running images if the installed binaries change. To update a test fixture after a binary change, recapture it from the new build.

See `D:/MinecraftMods/EvansComputerMod/docs/portable-computers.md` for server policies, filesystem limits and the checkpoint API. Checkpoints restore application state at program entry; exact instruction/stack continuation is the excluded phase 5.
