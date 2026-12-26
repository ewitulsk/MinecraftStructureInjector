# 1989 Mercury Grand Marquis LS (Create Aeronautics / Sable)

A drivable white Grand Marquis with a red velvet interior, built from Copycats+ shapes on a Sable physics body.
It drives, steers, brakes, honks and switches its lights from a Simulated **Linked Typewriter**, powered by four
Simulated **portable engines**, on Offroad wheel mounts. Everything a player needs is reachable in survival.

- Generator: [`examples/grand_marquis.py`](../examples/grand_marquis.py)
- Survival verification: [`scripts/verify_grand_marquis.py`](../scripts/verify_grand_marquis.py). **41/41 checks pass**
  both for the Create schematic (placed, then assembled) and for the Toolgun blueprint (printed straight into physics).
- Downloads and screenshots: [`gallery/grand-marquis`](../gallery/grand-marquis/README.md)

![Front three-quarter view](../gallery/grand-marquis/front-three-quarter.png)

## Required mods

Computed from the files by `mod_requirements` (every block, block entity, entity and nested item id, closed over
required dependencies). Minecraft 1.21.1, NeoForge 21.1.228+.

| Jar (Modrinth project) | Provides | Why |
| --- | --- | --- |
| `create-1.21.1-6.0.10.jar` (`LNytGWDc`) | create, flywheel, ponder | kinetics, seats, links, glue, latch |
| `create-aeronautics-bundled-1.21.1-1.3.2.jar` (`oWaK0Q19`) | simulated, offroad (+ aeronautics) | portable engines, typewriter, transmission, assembler, wheel mounts, tires |
| `sable-neoforge-1.21.1-2.0.5.jar` (`T9PomCSv`) | sable | the physics body |
| `copycats-3.0.9+mc.1.21.1-neoforge.jar` (`UT2M39wf`) | copycats | the body, doors, hood and trunk lids |
| `bits_n_bobs-2.3.5.jar` (`T8bvmqVZ`) | bits_n_bobs | headlamps and tail lamps |
| `azimuth-1.4.9.jar` (`RpH8tmT1`), `struts-1.3.1.jar` (`sHO3MhQx`) | azimuth, struts | required by Bits 'n' Bobs |
| `create_aeronautics_toolgun-0.3.6.jar` | create_aeronautics_toolgun | **only** for the `.excraft` blueprint |

No compat mod is needed: a Create schematic print keeps every configuration (see *Schematic fidelity*).

## Getting it into a world

**Survival, schematicannon.** Put `grand_marquis.nbt` in `<instance>/schematics/`, load it on a Schematic Table and
print it with a Schematicannon as usual; the schematic carries one Super Glue entity covering the car. Then open the
trunk (step onto the rear bumper), hold right-click on the **Physics Assembler** and drag: the whole glued car
becomes one physics body. The same lever disassembles it again.

**Survival, Toolgun printer / creative.** Put `grand_marquis.excraft` in `<instance>/enxv_aeronautics_structures/`.
Build it with the Toolgun's Portable Structure Printer (it takes the materials from adjacent inventories), or as an
operator run `/aerotoolgun print_blueprint grand_marquis <x y z>`. It arrives already simulated.

**Fuel.** The car is delivered unfuelled, exactly as a schematicannon would print it. Jump onto the front bumper,
then onto the nose, open the hood panels (right-click; they hinge along the car) and right-click each of the four
engines with coal, charcoal or any furnace fuel: click the top face anywhere but its centre (the centre is Create's
value box for the engine's rotation direction), or a side face. Two engines sit in each hood row.

## Driving

Open a front door, right-click the driver's seat, then right-click the typewriter on the centre console to take
control (right-click it again to hand control back; sneak to get out).

| Key | Action |
| --- | --- |
| W / S | forward / reverse (release both for neutral) |
| A / D | steer left / right (front wheels) |
| Space | brake (rear wheels) and brake lights |
| L | headlamps and tail lamps on / off |
| H | horn |

Top speed is about 3.8 blocks/s, full steering lock turns about 11 degrees per second. Hold W, then add A or D.

## How it works

The frame: +X is the front, z=0 the driver's side, y=0 the chassis layer; 16 x 5 x 5 cells at about 2.5:1 (the
body spans x 1..15, the lamp cells x=0 and x=15). Wheelbase 7, width 5, beltline at y=2, roof at 3.25.

**Drive train (256 RPM).** Four portable engines in the engine bay (2048 SU each at 32 RPM) feed a three-drive chain
across the car. A powered adjustable chain gearshift drops that into the tunnel at 2x; the Simulated directional
gearshift is the transmission (W powers its south receiver, S its north one); a second 2x stage runs down the
driver's side; the third 2x stage is the rear axle itself (an encased chain drive, a straight-through shaft). Two
wheel mounts at 16 SU/RPM load 8192 SU at 256 RPM, exactly the four engines' capacity. One redstone block inside
the console holds stages 1 and 2 at 2x; another inside the dash holds stage 0.

**Steering.** Offroad wheel mounts steer toward the side face that receives redstone: A powers the back face of the
driver-side front mount and the front face of the passenger-side one; D the opposite faces.

**Lights.** L keys a receiver in the trunk that pulses a powered toggle latch; the latch drives a transmitter on a
second frequency. Receivers strong-power the solid body blocks behind each lamp. The rear brake receivers touch
the transmitter, so braking lights the lamps too.

**Horn.** Two note blocks in the trunk floor, a third apart, with air above them.

## Probe results (the facts the design depends on)

Found in the modded lab and encoded in `WIRING` and the generator:

- A Create scroll value missing from NBT loads as 0: wheel mounts without `ScrollValue` have no suspension.
- A Create gearbox reverses straight-through connections, so it cannot join two wheels on one axle.
- Wheel mounts steer toward a powered side face; any powered block beside a mount steers that wheel (a stray
  redstone block next to a rear mount made the car pull hard to one side).
- Create link receivers weak-power all six neighbours: a trapdoor above one opens, and a lights receiver next to the
  lights transmitter latches itself on. The latch and the lamp receivers are therefore kept apart.
- A diode (the toggle latch) breaks without a full block under it and takes the links attached to it along.
- Portable engines on one shaft must be authored with matching directions (facing engines opposite): otherwise the
  engine started second flips to match the first, and forward would depend on fuelling order.
- Portable engines take fuel through a side face or off-centre on top; the top centre is the value box.
- Speed goes as wheel RPM over body mass (about 4 blocks/s per 256 RPM at 120 mass); tire size does not matter.
- At 2.5:1 the hood sits above standing eye height; the bumpers stand half a block proud so a player can climb to
  the nose and see into the bay.

## Schematic fidelity

`schematic_fidelity` runs Create's own print filter over every block entity. Of 186, eight lose keys, all intended:
the four engines lose their fuel (a survival player fuels them), the three chain gearshifts lose their current
`Signal` (recomputed from redstone), the Physics Assembler loses `IsPrimary` (runtime state). Wheel mounts keep their
tires and suspension, the typewriter its key bindings, links their frequencies, copycats their materials and
headlamps their colours.

## Known limits

- The horn uses the harp timbre (a note block takes its instrument from the block below it, and nothing sits under
  the car's floor).
- Brakes act on the rear wheels only (the front mounts carry the engine chain on top).
- Only the unrotated build was driven. Rotated prints are untested.
- The schematic route was verified by placing the schematic in the lab and running Create's print filter over it
  (`schematic_fidelity`), then assembling. A physical schematicannon run (with materials and gunpowder) was not
  performed; the cannon uses the same filter. If a print arrives without its glue, cover the car with Super Glue
  before using the assembler.
- The harness assembles with `/sable assemble area`, which selects the same connected blocks; the Physics
  Assembler's hold-and-drag gesture itself was not driven (it is reachable and visible from the rear bumper).
