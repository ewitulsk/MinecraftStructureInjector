# truck.py: drives the truck from an Xbox controller (services.cfg starts it at boot).
#
#   Left stick   drive and steer
#   A            play the clip on the dash (again: stop it)
#   B            brake (hold)
#   X            horn (hold)
#   Y            stop, then light the TNT
#   RB           which clip A plays: close-up or wide
#   LB           lamps on and off
import time
import controller
import peripheral
import shell

IRON = "minecraft:iron_ingot"
NAMES = ["forward", "reverse", "left", "right", "brake", "horn", "lights", "tnt"]
DYES = ["lime_dye", "orange_dye", "light_blue_dye", "magenta_dye", "red_dye", "yellow_dye", "white_dye", "gunpowder"]
CHANNEL = {name: i for i, name in enumerate(NAMES)}

CLIPS = ["/home/close.mp4", "/home/wide.mp4"]
STEP = 0.05          # seconds between looks at the controller
STEER_RATE = 60.0    # link strength per second: full lock in a quarter second
STOP_TIME = 1.2      # brakes on for this long before the TNT is lit, so it goes off inside the truck

link = None
sent = {}


def wire():
    """Set up the link module's channels. False when there is no module."""
    global link
    link = peripheral.find("redstone_link")
    if link is None:
        return False
    for name, dye in zip(NAMES, DYES):
        link.set_channel(CHANNEL[name], "minecraft:" + dye, IRON, "tx")
    sent.clear()
    return True


def wired():
    """False when this computer has moved into another truck, whose module nobody has set up. A truck printed while
    an old one (or its wreck) is still around takes over the running program."""
    return link is not None and link.get_channel(CHANNEL["forward"])["mode"] == "tx"



def drive(**powers):
    """Send only the links that changed."""
    changed = {CHANNEL[k]: v for k, v in powers.items() if sent.get(k) != v}
    if changed:
        link.set_outputs(changed)
        sent.update(powers)


while not wire():
    print("No Redstone Link Module: put one in a bay")
    time.sleep(2)
drive(**{name: 0 for name in NAMES})
print("Truck ready. Clip: " + CLIPS[0])
clip = None
which = 0
steer = 0.0
lamps = False
light_at = None
before = {}
neutral = {name: False for name in controller.BUTTONS}
neutral.update({name: 0.0 for name in controller.AXES})

def step():
    global before, which, lamps, light_at, clip, steer
    pad = controller.find()
    try:
        now = pad.state() if pad else neutral
    except peripheral.PeripheralError:   # it disconnected just now
        now = neutral
    pressed = [b for b in ("a", "y", "lb", "rb") if now[b] and not before.get(b)]
    before = now

    if "rb" in pressed:
        which = 1 - which
        print("Clip: " + CLIPS[which])
    if "lb" in pressed:
        lamps = not lamps
    if "a" in pressed:
        if clip is not None and shell.running(clip):
            shell.stop(clip)
            clip = None
        else:
            if clip is not None:
                shell.stop(clip)
            clip = shell.start("video play " + CLIPS[which] + " --screen")
            print("Playing " + CLIPS[which])
    if "y" in pressed and light_at is None:
        light_at = time.time() + STOP_TIME
        print("TNT!")

    # The keyboard's sticks are all or nothing: turn the wheels over a few steps.
    target = now["lx"] * 15
    steer += max(-STEER_RATE * STEP, min(STEER_RATE * STEP, target - steer))
    turn = int(round(steer))
    go = now["ly"] if light_at is None else 0
    drive(forward=15 if go > 0.3 else 0, reverse=15 if go < -0.3 else 0,
          left=max(0, -turn), right=max(0, turn),
          brake=15 if now["b"] or light_at is not None else 0,
          horn=15 if now["x"] else 0, lights=15 if lamps else 0,
          tnt=15 if light_at is not None and time.time() >= light_at else 0)
    if light_at is not None and time.time() > light_at + 2:
        light_at = None                  # still here (no TNT left): drive on


look = 0
while True:
    try:
        if time.time() >= look:
            look = time.time() + 1
            if not wired() and wire():
                print("New truck: link module set up")
        step()
    except Exception as e:               # never drive on without a hand on the wheel
        print("Stopping: %r" % (e,))
        try:
            wire()
            drive(**{name: 15 if name == "brake" else 0 for name in NAMES})
        except Exception:
            pass
        time.sleep(0.5)
    time.sleep(STEP)
