"""Self-starting ECM rover: stop, drive, stop through a programmable Create radio link.

The creative motor makes the demo independent of refuelling; it is a lab fixture.
The NBT carries drive.py and the boot command. Nothing is installed on the host disk.
"""
from pathlib import Path
import argparse
from structurelab.builder import Structure
from structurelab import create as c
from structurelab import computer

TERMINAL = (5, 3, 2)
INTERFACE = (6, 3, 2)
CLUTCH = (3, 1, 1)
FREQUENCY = ("diamond", "emerald")
PROGRAM = '''import shell
import peripheral
shell.sleep(2.0)
link = peripheral.find('redstone_link')
while link is None:
    shell.sleep(0.1)
    link = peripheral.find('redstone_link')
link.set_channel(0, 'minecraft:diamond', 'minecraft:emerald', 'tx')
while True:
    link.set_output(0, 15)
    print('ROVER STOP')
    shell.sleep(12.0)
    link.set_output(0, 0)
    print('ROVER DRIVE')
    shell.sleep(4.0)
'''


def build():
    s = Structure((9, 5, 5))
    s.fill((1, 2, 1), (7, 2, 3), "yellow_concrete")
    for x in (2, 6):
        c.wheel_mount(s, (x, 1, 1), "north", "offroad:small_tire", 10)
        c.wheel_mount(s, (x, 1, 3), "south", "offroad:small_tire", 10)
    s.set((2, 1, 2), "create:encased_chain_drive", {"axis": "z", "axis_along_first": True, "part": "start"})
    s.set((3, 1, 2), "create:encased_chain_drive", {"axis": "z", "axis_along_first": True, "part": "end"})
    s.set(CLUTCH, "create:clutch", {"axis": "z", "powered": True})
    s.set((3, 1, 0), "create:creative_motor", {"facing": "south"},
          c.be("create:creative_motor", ScrollValue=c.nbt.Int(64)))
    c.redstone_link(s, (3, 2, 1), "up", FREQUENCY)
    computer.terminal(s, TERMINAL, {"drive.py": PROGRAM, "README.txt": "Computer rover demo\n"}, startup="python drive.py")
    computer.redstone_link_interface(s, INTERFACE)
    c.seat(s, (4, 3, 2), "red")
    c.physics_assembler(s, (1, 3, 2), "west")
    c.super_glue(s, (1, 1, 0), (7, 3, 3))
    s.view("rover", (11, 5, -7), [dict(id="overview", **s.look_at((11, 5, -7), (4, 2, 2)))], spawn=True)
    return s


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=Path("artifacts/computer-rover/computer_rover.nbt"))
    args = ap.parse_args()
    print(build().save(args.output))
