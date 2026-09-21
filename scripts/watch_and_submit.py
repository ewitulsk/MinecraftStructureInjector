"""Watch a build script, rebuild on change, auto-submit to the lab.

The QoL loop: `python scripts/watch_and_submit.py examples/us_bank.py`
reruns the script whenever it (or its local imports) change, bakes any
declared regions, submits the NBT, and prints the job revision so
captures stream in without manual submit calls.

Convention: the script must accept an output directory as argv[1] and
write `<name>.nbt` there; the newest .nbt it produces is submitted.

Ctrl-C to stop. Polls mtimes once a second — no extra dependencies.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _script_files(script: Path) -> set[Path]:
    """The script plus any local modules it sits next to."""
    files = {script}
    for d in (script.parent, REPO / "python"):
        files.update(d.rglob("*.py"))
    return files


def _mtimes(files) -> dict:
    return {f: f.stat().st_mtime for f in files if f.exists()}


def run_once(script: Path, outdir: Path) -> None:
    before = {p.name for p in outdir.glob("*.nbt")}
    proc = subprocess.run(
        [sys.executable, str(script), str(outdir)],
        cwd=REPO, capture_output=True, text=True, timeout=300)
    sys.stdout.write(proc.stdout)
    if proc.returncode != 0:
        print(proc.stderr[-4000:], file=sys.stderr)
        return
    new = [p for p in outdir.glob("*.nbt") if p.name not in before]
    if not new:
        new = sorted(outdir.glob("*.nbt"), key=lambda p: p.stat().st_mtime)
    if not new:
        print("watch: no .nbt produced", file=sys.stderr)
        return
    nbt = new[-1]
    from structurelab.server import rpc  # submit via the live lab
    from procgen import bake
    from structurelab.builder import Structure
    s = Structure.load(nbt)
    if s.regions:
        bake(s)
        s.save(nbt)
        print(f"watch: baked {len(s.regions)} region(s) -> {nbt.name}")
    job = rpc("submit", path=str(nbt.resolve()))
    print(f"watch: submitted {nbt.name} revision {job.get('revision')}",
          flush=True)


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    script = Path(sys.argv[1]).resolve()
    outdir = Path(tempfile.mkdtemp(prefix="watchlab_"))
    print(f"watch: {script} -> {outdir} (Ctrl-C to stop)", flush=True)
    watched = _script_files(script)
    mtimes = _mtimes(watched)
    run_once(script, outdir)
    try:
        while True:
            time.sleep(1)
            watched |= _script_files(script)
            now = _mtimes(watched)
            if now != mtimes:
                mtimes = now
                run_once(script, outdir)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
