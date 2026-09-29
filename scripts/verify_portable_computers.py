"""Live NBT checks: copied identities, embedded binary files, powered-off and idle computers."""
import base64
import argparse
import hashlib
import json
from pathlib import Path
import time
import nbtlib as nbt
from structurelab.builder import Structure
from structurelab.computer import terminal
from structurelab.server import rpc, connection_path
from structurelab.vehicle import clear_bodies, submit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reload", action="store_true", help="Verify existing fixtures after restarting the lab")
    args = ap.parse_args()
    output = Path(__file__).resolve().parents[1] / "artifacts/computer-rover"
    # Deliberately poorly compressible, >64 KiB: NBT must use a byte array rather than TAG_String.
    binary = b"".join(hashlib.sha256(str(i).encode()).digest() for i in range(2600))
    files = {"proof.py": "import shell\ncount = int(shell.read_file('boot-count') or '0') + 1\nshell.write_file('boot-count', str(count))\nprint('PORTABLE BOOT')\n", "etc/state.bin": binary}
    s = Structure((12, 3, 3))
    points = [(1, 1, 1), (4, 1, 1), (7, 1, 1), (10, 1, 1)]
    for i, p in enumerate(points):
        terminal(s, p, files, powered=i != 2, startup="python proof.py" if i < 2 else "")
        s.blocks[p][2]["computerId"] = nbt.IntArray([1, 2, 3, 4])  # deliberately identical source IDs
    path = output / "portable_fixtures.nbt"
    if not args.reload:
        s.save(path)
        clear_bodies()
        rpc("tick", action="freeze")
        submit(str(path))
    rpc("tick", action="unfreeze")
    deadline = time.monotonic() + 15
    tags = []
    while time.monotonic() < deadline:
        tags = [nbt.parse_nbt(t) for t in rpc("block_entities", positions=points).values()]
        screens = ["".join(chr(c) for c in base64.b64decode(str(t["framebuffer"])) if 32 <= c < 127) for t in tags]
        if (args.reload or ("PORTABLE BOOT" in screens[0] and "PORTABLE BOOT" in screens[1])) and "Welcome to Terminal OS" in screens[3]:
            break
        time.sleep(0.2)
    if args.reload:
        assert "PORTABLE BOOT" not in screens[0] and "PORTABLE BOOT" not in screens[1], "Completed command restarted"
    else:
        assert "PORTABLE BOOT" in screens[0] and "PORTABLE BOOT" in screens[1], "Copied computers did not boot"
    assert "Welcome to Terminal OS" in screens[3] and "PORTABLE BOOT" not in screens[3], "Idle computer ran a program"
    assert int(tags[2]["wasRunning"]) == 0 and "Welcome to Terminal OS" not in screens[2], "Off computer booted"
    ids = [tuple(int(v) for v in t["computerId"]) for t in tags]
    assert len(set(ids)) == 4 and (1, 2, 3, 4) not in ids, "Copied IDs were shared"
    import uuid
    roots = [connection_path.parents[1] / "saves/structurelab/computer-data" / str(uuid.UUID(int=sum((v & 0xffffffff) << shift for v, shift in zip(identity, (96, 64, 32, 0))))) for identity in ids]
    assert all((root / "boot-count").read_text() == "1" for root in roots[:2]), "Finite command ran more than once"
    for root in roots:
        assert (root / "etc/state.bin").read_bytes() == binary, "Binary disk data changed"
    if args.reload:
        old = json.loads((output / "portable-checks.json").read_text())
        assert ids == [tuple(v) for v in old["identities"]], "Identities changed across restart"
        assert (roots[0] / "independent.txt").read_text() == "copy A only", "Saved file was lost across restart"
    else:
        (roots[0] / "independent.txt").write_text("copy A only")
    assert not (roots[1] / "independent.txt").exists(), "Copies share storage"
    assert all(t["diskImage"].tag_id == 7 for t in tags), "Disk image is not an NBT byte array"
    fidelity = rpc("fidelity")
    lost = fidelity["blocks"]["evanscomputermod:terminal_block"]["lost_keys"]
    assert not {"diskImage", "wasRunning", "startupCommand", "imageVersion"}.intersection(lost), "Create strips portable state"
    receipt = dict(status="PASS", identities=ids, distinct_disks=True, off_preserved=True, idle_preserved=True,
                   binary_bytes=len(binary), boot_copies=2, server_reload=args.reload, fidelity=fidelity)
    (output / "portable-checks.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
