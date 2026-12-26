"""Cold-place and assemble a portable controller; measure its clutch signal and body movement.

Requires the modified ECM jar and its Wasmtime sidecar in a hidden modded lab.
Set STRUCTURELAB_CONNECTION to that lab's connection file. No terminal interaction is performed.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import time
import nbtlib as nbt
from structurelab.server import rpc
from structurelab import vehicle

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("computer_rover", ROOT / "examples/computer_rover.py")
rover = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rover)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=ROOT / "artifacts/computer-rover")
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    s = rover.build()
    path = args.output / "computer_rover.nbt"
    s.save(path)
    body = vehicle.assemble(str(path), s.size, structure_min=(1, 1, 0))
    print("BODY", body.uuid, body.origin, flush=True)
    samples = []
    receipt = dict(status="FAIL", error="Verification interrupted", samples=samples)
    try:
        for _ in range(23):
            t = body.block_entities(rover.INTERFACE)[rover.INTERFACE]
            tag = nbt.parse_nbt(t)
            channels = tag.get("link", {}).get("channels", [])
            power = int(channels[0]["output"]) if channels else None
            samples.append({"time": time.monotonic(), "pos": body.state()["pos"], "radio": power,
                            "clutch": body.blocks(rover.CLUTCH)[rover.CLUTCH]})
            time.sleep(1)
        terminal = nbt.parse_nbt(body.block_entities(rover.TERMINAL)[rover.TERMINAL])
        import base64, io, zipfile
        with zipfile.ZipFile(io.BytesIO(bytes(int(v) & 255 for v in terminal["diskImage"]))) as image:
            assert image.read("drive.py").decode() == rover.PROGRAM, "Controller bytes changed"
        assert int(terminal["wasRunning"]) == 1, "Controller did not boot"
        assert str(terminal["startupCommand"]) == "python drive.py"
        drive = []; stop = []
        for a, b in zip(samples, samples[1:]):
            if a["radio"] != b["radio"]: continue
            distance = math.hypot(b["pos"][0] - a["pos"][0], b["pos"][2] - a["pos"][2])
            (drive if a["radio"] == 0 else stop if a["radio"] == 15 else []).append(distance)
        assert drive and stop, "Did not observe drive and stop phases"
        assert max(drive) > 0.15, "Radio toggled but rover did not move"
        assert min(stop) < max(drive) / 3, "Clutch failed to stop rover"
        receipt = dict(status="PASS", samples=samples, drive_distances=drive, stop_distances=stop,
                       computer_id=[int(i) for i in terminal["computerId"]], body=body.state(),
                       controller_embedded=True, manual_terminal_interactions=0)
    except Exception as ex:
        receipt = dict(status="FAIL", error=str(ex), samples=samples, body_uuid=body.uuid)
        raise
    finally:
        (args.output / "motion.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
