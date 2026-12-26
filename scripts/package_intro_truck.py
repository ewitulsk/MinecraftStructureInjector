"""Collect the staged intro truck for a real instance: blueprint, computer disk, mod jar and an install script.

    python scripts/package_intro_truck.py [--output artifacts/intro_truck/package]
"""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "python"), str(ROOT / "examples")]
import intro_truck as truck

INSTALL = r'''# Installs the intro truck into one Prism instance and one world. Close Minecraft first.
#   .\install.ps1 -World "New World (10)"
param(
    [Parameter(Mandatory)][string]$World,
    [string]$Game = "$env:APPDATA\PrismLauncher\instances\1.21.1 Create Testbed\minecraft"
)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$save = Join-Path $Game "saves\$World"
if (-not (Test-Path (Join-Path $save "level.dat"))) { throw "No world '$World' in $Game\saves" }
$mods = Join-Path $Game "mods"
$jar = "evanscomputermod-mc1.21.1-1.0.0.jar"
$old = Join-Path $mods $jar
if (Test-Path $old) {
    try { [IO.File]::Open($old, "Open", "ReadWrite", "None").Close() } catch { throw "Close Minecraft first: $jar is in use" }
    $backup = Join-Path $Game ("ecm-backup\" + (Get-Date -Format "yyyyMMdd-HHmmss"))
    New-Item -ItemType Directory -Force $backup | Out-Null
    Copy-Item $old $backup
    Write-Host "Backed up the old mod jar to $backup"
}
Copy-Item (Join-Path $here "mods\$jar") $mods -Force
$blueprints = Join-Path $Game "enxv_aeronautics_structures"
New-Item -ItemType Directory -Force $blueprints | Out-Null
Copy-Item (Join-Path $here "intro_truck.excraft") $blueprints -Force
$disk = Join-Path $save "computer-data\@@ID@@"
New-Item -ItemType Directory -Force (Join-Path $disk "home") | Out-Null
Copy-Item (Join-Path $here "disk\services.cfg") $disk -Force
Copy-Item (Join-Path $here "disk\home\*") (Join-Path $disk "home") -Force
Write-Host "Installed. In the world: /aerotoolgun print_blueprint intro_truck ~ ~1 ~8"
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", type=Path, default=ROOT / "artifacts/intro_truck/package")
    ap.add_argument("--build", type=Path, default=ROOT / "artifacts/intro_truck")
    args = ap.parse_args()
    out = args.output
    (out / "disk/home").mkdir(parents=True, exist_ok=True)
    (out / "mods").mkdir(exist_ok=True)
    source = ROOT / "examples/intro_truck_disk"
    shutil.copyfile(source / "services.cfg", out / "disk/services.cfg")
    shutil.copyfile(source / "home/truck.py", out / "disk/home/truck.py")
    for clip in ("close.mp4", "wide.mp4"):
        shutil.copyfile(args.build / "clips" / clip, out / "disk/home" / clip)
    shutil.copyfile(args.build / "intro_truck.excraft", out / "intro_truck.excraft")
    for jar in (args.build / "mods").glob("*.jar"):
        shutil.copyfile(jar, out / "mods" / jar.name)
    (out / "install.ps1").write_text(INSTALL.replace("@@ID@@", str(truck.COMPUTER_ID)), encoding="utf-8")
    shutil.copyfile(ROOT / "docs/INTRO_TRUCK.md", out / "README.md")
    for p in sorted(out.rglob("*")):
        if p.is_file():
            print(f"{p.stat().st_size:>10}  {p.relative_to(out)}")


if __name__ == "__main__":
    main()
