"""Drive the intro truck in a modded hidden lab: boot, pair, sit, drive, steer, brake, play both clips, blow it up.

The player pairs, sits and presses like a person; only the controller's keys arrive through the lab (`controller`),
since a hidden window must not read the real keyboard. Needs current ECM jars and STRUCTURELAB_CONNECTION.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "python"), str(ROOT / "examples")]
import intro_truck as truck
from structurelab import computer, server, vehicle
from structurelab.server import rpc


CLIP_SECONDS = 3.4


def disk(clips: Path) -> dict:
    base = ROOT / "examples/intro_truck_disk"
    files = {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}
    return {**files, "home/close.mp4": clips / "close.mp4", "home/wide.mp4": clips / "wide.mp4"}


class Run:
    def __init__(self, out: Path):
        self.out, self.checks, self.body = out, [], None

    def check(self, name, ok, detail=None):
        self.checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print("ok  " if ok else "FAIL", name, "" if detail is None else detail, flush=True)
        return ok

    def pad(self, *inputs, seconds=0.0, sample=0.25):
        rpc("controller", inputs=list(inputs))
        rows, t0 = [], time.monotonic()
        while time.monotonic() - t0 < seconds:
            s = self.body.state()
            rows.append({"t": time.monotonic() - t0, "pos": s["pos"], "heading": s["heading"], "tilt": s["tilt"]})
            time.sleep(sample)
        return rows

    def tap(self, button):
        self.pad(button, seconds=0.25)
        self.pad()

    def view(self, name, pos, yaw=None, pitch=None, target=None, width=1280, fov=70):
        if target:
            from structurelab import camera
            yaw, pitch = (camera.look_at(pos, target)[k] for k in ("yaw", "pitch"))
        meta = server._camera_request(pos=pos, yaw=yaw, pitch=pitch, fov=fov, width=width)
        from PIL import Image
        Image.open(meta["file"]).convert("RGB").save(self.out / f"{name}.jpg", quality=90)

    def seat_view(self, name, pitch=22, turn=12):
        """What the driver sees, turned a little towards the middle of the dash."""
        from PIL import Image
        meta = server._camera_request(player_view=True, yaw=turn - 90 - self.body.state()["heading"], pitch=pitch, fov=70, width=1280)
        Image.open(meta["file"]).convert("RGB").save(self.out / f"{name}.jpg", quality=90)

    def board(self):
        eye = self.body.world((9, 1, 3), (0.5, 0.1, 0.5))
        rpc("player", mode="creative", pos=[eye[0], eye[1] + 60, eye[2]])  # the camera leaves a spectator
        time.sleep(0.7)

    def sit(self):
        aim = self.body.aim_use(truck.SEATS["driver"], (0.5, 0.45, 0.5))
        time.sleep(0.7)
        me = rpc("player")
        self.check("the player sits in the driver's seat", "vehicle" in me, [aim.get("on_target"), me.get("vehicle"), me["pos"]])

    def samples(self):
        """How much sound the truck's speaker has played."""
        return next(iter(rpc("computer_status", positions=[self.body.plot(truck.SPEAKER)], absolute=True).values()))["samples_played"]

    def outside(self, name, back=9, side=9, up=5):
        s = self.body.state()["pos"]
        self.view(name, [s[0] + back, s[1] + up, s[2] + side], target=[s[0], s[1] + 1, s[2]])


def speed(rows):
    rows = rows[len(rows) // 2:]
    a, b = rows[0], rows[-1]
    return math.hypot(b["pos"][0] - a["pos"][0], b["pos"][2] - a["pos"][2]) / (b["t"] - a["t"])


def drive(r):
    rows = r.pad("ls_up", seconds=4)
    v = speed(rows)
    r.check("left stick up drives forward", v > 1 and rows[-1]["pos"][0] > rows[0]["pos"][0] + 1, round(v, 2))
    rows = r.pad("ls_up", "ls_left", seconds=3)
    left = rows[-1]["heading"] - rows[0]["heading"]
    rows = r.pad("ls_up", "ls_right", seconds=4)
    right = rows[-1]["heading"] - rows[len(rows) // 3]["heading"]
    r.check("left and right steer opposite ways", left * right < 0 and min(abs(left), abs(right)) > 5, [round(left, 1), round(right, 1)])
    rows = r.pad("b", seconds=2)
    r.check("B brakes to a stop", speed(rows) < 0.3, round(speed(rows), 2))
    rows = r.pad("ls_down", seconds=3)
    r.check("left stick down reverses", speed(rows) > 0.5, round(speed(rows), 2))
    r.pad("b", seconds=1.5)
    r.tap("lb")
    for clip in ("close", "wide"):
        quiet = r.samples()
        time.sleep(0.5)
        r.check(f"{clip}: control, the speaker is quiet first", r.samples() == quiet)
        r.tap("a")
        time.sleep(1.5)
        r.seat_view(f"clip_{clip}")
        time.sleep(4)
        played = r.samples() - quiet
        r.check(f"{clip}: the speaker played the whole sound", played > 0.9 * CLIP_SECONDS * 22050, played)
        r.tap("rb")
    clip_and_drive(r, "the clip")
    r.outside("lamps_on")
    r.seat_view("seat")


def clip_and_drive(r, label):
    quiet = r.samples()
    r.tap("a")
    rows = r.pad("ls_up", seconds=2.5)
    r.check(f"{label}: the truck drives while it plays", speed(rows) > 1 and r.samples() > quiet, [round(speed(rows), 2), r.samples() - quiet])
    r.pad("b", seconds=2)


def leftover(r, args):
    """Print a second truck while the first still stands: it takes over the running computer, and must keep it."""
    old = r.body
    vehicle.command(f"aerotoolgun print_blueprint intro_truck {int(args.at[0])} {int(args.at[1])} {int(args.at[2]) + 30}")
    time.sleep(4)
    new = next(b for b in vehicle.bodies() if b["uuid"] != old.uuid)
    r.body = vehicle.Body(new["uuid"], tuple(new["plot_min"]))
    rpc("controller", connected=False)
    vehicle.command("ride @a[limit=1] dismount")
    time.sleep(0.5)
    r.board()
    r.sit()
    r.pad(seconds=1.5)
    rows = r.pad("ls_up", seconds=2.5)
    r.check("beside an old truck: the new one drives", speed(rows) > 1, round(speed(rows), 2))
    r.pad("b", seconds=1)
    clip_and_drive(r, "beside an old truck")
    x, y, z = old.plot(truck.TERMINAL)
    vehicle.command(f"setblock {x} {y} {z} minecraft:air")
    time.sleep(1)
    clip_and_drive(r, "the old truck's Terminal is gone")


def boom(r, s, args):
    r.tap("y")
    t0 = time.monotonic()
    before = r.body.state()["pos"]
    shots = 0
    seen = False
    while time.monotonic() - t0 < 9:
        n = [e for e in rpc("entities", min=[before[0] - 30, before[1] - 10, before[2] - 30], max=[before[0] + 30, before[1] + 30, before[2] + 30])["entities"] if e["type"] == "minecraft:tnt"]
        seen = seen or len(n) > 0
        if shots < 6 and time.monotonic() - t0 > (2.5, 4.8, 5.2, 5.6, 6.2, 7.5)[shots]:
            r.view(f"boom_{shots}", [before[0] + 14, before[1] + 7, before[2] + 14], target=[before[0], before[1] + 1, before[2]])
            shots += 1
        time.sleep(0.1)
    r.check("Y lit the TNT", seen)
    left = sum(1 for p, v in r.body.blocks(*s.blocks).items() if "air" not in v) if any(b["uuid"] == r.body.uuid for b in vehicle.bodies()) else 0
    r.check("the truck blew up", left < len(s.blocks) * 0.7, f"{left} of {len(s.blocks)} blocks left on the body")
    # The next take: clear the wreck, print again, climb in. The controller is still paired.
    rpc("camera_release")
    rpc("controller", connected=False)
    vehicle.command("sable remove @e")
    r.body = vehicle.print_toolgun(str(args.blueprint), "intro_truck", pos=(int(args.at[0]), int(args.at[1]), int(args.at[2]) + 30))
    time.sleep(6)
    r.board()
    r.sit()
    r.pad(seconds=1.5)
    rows = r.pad("ls_up", seconds=2.5)
    r.check("retake: the paired controller drives the new truck", speed(rows) > 1, round(speed(rows), 2))
    r.pad("b", seconds=0.5)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", type=Path, default=ROOT / "artifacts/intro_truck/verify")
    ap.add_argument("--clips", type=Path, default=ROOT / "artifacts/intro_truck/clips")
    ap.add_argument("--at", type=float, nargs=3, default=(0, -58, 0), help="Where to print; pick ground without a crater")
    ap.add_argument("--blueprint", type=Path, help="Print this .excraft instead of assembling the structure")
    ap.add_argument("--part", choices=("drive", "boom", "leftover"), required=True,
                    help="drive: controls, clips, sound. boom: TNT, then a retake. leftover: a new truck beside an old one")
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    r = Run(args.output)
    s, _ = truck.build()
    rpc("camera_release")
    rpc("controller", connected=False)                                        # an earlier run may still hold a stick
    vehicle.clear_bodies()
    vehicle.command("kill @e[type=item]")
    world = server.connection_path.parents[1] / "saves/structurelab"
    log = computer.write_disk(world, truck.COMPUTER_ID, disk(args.clips))
    if args.blueprint:
        rpc("player", mode="creative", pos=[args.at[0] - 14, args.at[1] + 60, args.at[2] - 6])
        time.sleep(1.5)                                                       # let the ground there load
        r.body = vehicle.print_toolgun(str(args.blueprint), "intro_truck", pos=tuple(int(v) for v in args.at))
    else:
        path = args.output / "truck.nbt"
        s.save(path)
        r.body = vehicle.assemble(str(path), s.size)
    try:
        time.sleep(6)
        r.check("every block survived assembly", not (bad := r.body.integrity(s)), bad or None)
        st = rpc("computer_status", positions=[r.body.plot(truck.TERMINAL)], absolute=True)
        st = next(iter(st.values()), {})
        r.check("the computer booted by itself", st.get("worker_alive"), st)
        r.check("it is the authored computer", st.get("id") == str(truck.COMPUTER_ID))
        r.outside("parked")
        # Stand beside the open cabin, pair the controller with the Terminal, then sit down.
        rpc("player", mode="creative", item="evanscomputermod:wireless_controller")
        r.board()
        aim = r.body.aim_use(truck.TERMINAL, (0.05, 0.5, 0.5))
        r.check("pairing: the crosshair reaches the Terminal", aim.get("on_target"), aim)
        time.sleep(0.7)
        r.sit()
        # The first aim after sitting down is still the old view: look until the crosshair is on the glass (a miss clicks nothing).
        for _ in range(3):
            time.sleep(0.7)
            aim = r.body.aim_use(truck.WINDSCREEN, (0.95, 0.5, 0.5))
            if aim.get("on_target"):
                break
        for _ in range(8):                                                    # the receiver answers over the radio
            time.sleep(0.5)
            if server.rpc("controller_state").get("player") == 1:
                break
        r.check("right-clicking the windscreen connects the controller", server.rpc("controller_state").get("player") == 1,
                [aim.get("on_target"), aim.get("result"), server.rpc("controller_state")])
        r.body.aim_use(truck.WINDSCREEN, (0.95, 0.5, 0.5))
        time.sleep(0.5)
        r.check("a second right-click lets go", not server.rpc("controller_state")["active"])
        r.pad(seconds=1.5)
        {"drive": lambda: drive(r), "boom": lambda: boom(r, s, args), "leftover": lambda: leftover(r, args)}[args.part]()
    finally:
        try:
            rpc("controller", connected=False)
        except Exception:
            pass
        ok = all(c["ok"] for c in r.checks)
        (args.output / f"result-{args.part}.json").write_text(json.dumps({"status": "PASS" if ok else "FAIL", "checks": r.checks}, indent=2))
        print("PASS" if ok else "FAIL", f"{sum(c['ok'] for c in r.checks)}/{len(r.checks)}")


if __name__ == "__main__":
    main()
