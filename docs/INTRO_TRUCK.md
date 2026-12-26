# Intro truck

An off-roader driven by an EvansComputerMod computer with the Wireless ("Xbox") Controller. One button plays a recorded
clip on the dash with sound, another blows the truck up.

## Install (once)

Close Minecraft, open PowerShell in this folder and name the world:

```powershell
.\install.ps1 -World "New World (10)"
```

It backs up and replaces the EvansComputerMod jar (the truck's program needs the new `shell.start`, and the new jar
fixes a freeze during video playback), adds the Toolgun blueprint, and fills the truck computer's disk in that world.
Run it again for each other world you film in.

Give Minecraft 8 GB of memory (Prism: the instance's Settings > Java > Memory). With this many mods it needs almost 3 GB
before you start; when a 3 GB test game ran full, the clip's sound came out short and choppy.

## One take

1. Stand on flat ground (cheats on) and print the truck: `/aerotoolgun print_blueprint intro_truck ~ ~1 ~8`
2. First time only: right-click the Terminal (right end of the dash) with the Wireless Controller to pair it.
   It stays paired with every truck you print in that world.
3. Right-click the driver's seat (left, behind the screen) with the controller in your hand.
4. Set the camera (F5, F1) **now**: while the controller is connected the keyboard belongs to it.
5. Look out of the **windscreen** and right-click: connected. (Right-clicking a screen or the Terminal uses that instead.)
   Another right-click lets go; so does Escape. In creative, don't left-click: it breaks the truck.

| Controller | Key | Does |
| --- | --- | --- |
| Left stick | W A S D | drive and steer |
| A | J | play the clip (again: stop it) |
| B | K | brake |
| X | U | horn |
| Y | I | brake to a stop, then light the TNT |
| RB | E | which clip A plays: close-up (at first) or wide |
| LB | Q | lamps |

After Y the truck stops for 1.2 s, then the fuse burns 4 s: the blast comes about 5 s after the press.

## Next take

`/sable remove @e` removes **every** Sable structure near you, wreck included (use `@n` for only the nearest one), then
print again, away from the crater. All trucks are the same computer. If an old truck or its wreck is still around, the
newest truck takes over the running program within a second, so it drives, but clearing first is tidier.

## Known risk: a rare crash in the blast

Sable 2.0.5 can crash the game while it splits the wreck into pieces ("Sub-level assembly attempted inside plot of
already removed sub-level"). It happened once in about 35 test blasts. Film in a copy of the world, and record to
MKV rather than MP4 so that a crash doesn't lose the take. `sub_level_splitting = false` in `config/sable-common.toml`
turns the splitting off, but then the wreck stays in one piece; that setting has not been tested here.

## Changing things

- Building the package: `python examples/intro_truck.py --output artifacts/intro_truck/intro_truck.nbt`, then
  `python scripts/package_intro_truck.py`. It takes your clips from `artifacts/intro_truck/clips/` (`close.mp4`,
  `wide.mp4`) and the EvansComputerMod jar from `artifacts/intro_truck/mods/`; neither is in this repository.
- Clips: `disk/home/close.mp4` and `wide.mp4`. The dash is 3:2 but 768x288 pixels, so squash a 3:2 picture to 768x288.
- Buttons and timing: `disk/home/truck.py` (in the game: `/home/truck.py`).
- The truck: `examples/intro_truck.py`; `scripts/package_intro_truck.py` rebuilds this folder.
- Power is a hidden creative motor under the floor. It does 6 to 7 blocks/s; `--suspension 20` about doubles that.

## Tests

`scripts/verify_intro_truck.py --part drive`, `--part boom` and `--part leftover` (a new truck beside an old one), in a modded lab with the package's mod jar
(`--extra-mods artifacts/intro_truck/mods`). The player pairs, sits and connects by right-click; the buttons are sent
as the controller's own messages because a hidden window has no real keyboard.
