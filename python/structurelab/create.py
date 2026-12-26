"""Typed authoring helpers for Create and its vehicle addons (Simulated, Offroad, Copycats+).

Every helper writes the block-entity NBT exactly as the mod reads it (keys verified against the 1.21.1 jars and
the live lab's `inspect_block_entities`). Kinetic network state (Speed, Network, ...) is never authored: Create
rebuilds it on the first tick. Runtime ownership (CurrentUser, sub-level UUIDs) is never authored either.
"""
from __future__ import annotations
import nbtlib as nbt
from .builder import Structure

GLFW = {"space": 32, "a": 65, "b": 66, "c": 67, "d": 68, "e": 69, "f": 70, "g": 71, "h": 72, "l": 76, "q": 81,
        "r": 82, "s": 83, "w": 87, "x": 88, "z": 90, "left_shift": 340, "left_control": 341,
        "right": 262, "left": 263, "down": 264, "up": 265}

# Offroad tire radii in blocks (TireLike records in the offroad jar).
TIRES = {"offroad:small_tire": 0.75, "offroad:tire": 0.96875, "offroad:large_tire": 1.25, "offroad:monstrous_tire": 2.0}


def ns(name: str) -> str:
    return name if ":" in name else "minecraft:" + name


def item(name: str | None, count: int = 1) -> nbt.Compound:
    """A 1.21 codec item stack; None is the empty stack."""
    if not name:
        return nbt.Compound()
    return nbt.Compound({"id": nbt.String(ns(name)), "count": nbt.Int(count)})


def state(name: str, properties: dict | None = None) -> nbt.Compound:
    tag = nbt.Compound({"Name": nbt.String(ns(name))})
    if properties:
        tag["Properties"] = nbt.Compound({k: nbt.String(str(v).lower()) for k, v in properties.items()})
    return tag


def be(block_entity_id: str, **fields) -> nbt.Compound:
    return nbt.Compound({"id": nbt.String(block_entity_id), **fields})


# ---------------------------------------------------------------- copycats

# Copycats+ blocks whose block entity is copycats:multistate_copycat, with their part names (one material per part).
_BYTE = [f"{v}_{a}{b}" for v in ("top", "bottom") for a in ("north", "south") for b in ("east", "west")]
MULTISTATE_PARTS = {
    "copycats:copycat_slab": ["top", "bottom"],
    "copycats:copycat_byte": _BYTE,
    "copycats:copycat_half_layer": ["positive_layers", "negative_layers"],
    "copycats:copycat_stacked_half_layer": ["positive_layers", "negative_layers"],
    "copycats:copycat_vertical_half_layer": ["positive_layers", "negative_layers"],
    "copycats:copycat_board": ["up", "down", "north", "south", "east", "west"],
    "copycats:copycat_byte_panel": ["bottom_left", "bottom_right", "top_left", "top_right"],
}


def copycat(s: Structure, pos, block: str, material: str, properties: dict | None = None,
            material_properties: dict | None = None, connected: bool = True):
    """A single-material copycat (Create copycat_step/panel or any Copycats+ shape).

    The `Item` must match the material or the copycat resets to its base on load, so both are always written.
    Multistate shapes (slab, byte, half layers, board, byte panel) get the material on every part.
    """
    block = ns(block) if ":" in block else "copycats:" + block
    if block in MULTISTATE_PARTS:
        mat = material if not material_properties else (material, material_properties)
        return copycat_parts(s, pos, block, {p: mat for p in MULTISTATE_PARTS[block]}, properties, connected)
    s.set(pos, block, properties, be("copycats:copycat" if block.startswith("copycats:") else "create:copycat",
                                     Material=state(material, material_properties), Item=item(material),
                                     EnableCT=nbt.Byte(1 if connected else 0)))
    return s


def copycat_parts(s: Structure, pos, block: str, parts: dict[str, str | tuple[str, dict]], properties: dict | None = None,
                  connected: bool = True):
    """A multi-state Copycats+ block (slab, byte, board, byte_panel, half_layer...). Each part (named after its
    blockstate property, e.g. 'top_northeast' or 'positive_layers') gets its own material."""
    data = nbt.Compound()
    for part, material in parts.items():
        mat, props = (material, None) if isinstance(material, str) else material
        data[part] = nbt.Compound({"material": state(mat, props), "consumedItem": item(mat), "enableCT": nbt.Byte(1 if connected else 0)})
    block = block if ":" in block else "copycats:" + block
    s.set(pos, block, properties, be("copycats:multistate_copycat", material_data=data))
    return s


# ---------------------------------------------------------------- redstone links and controls

def frequency(pair: tuple[str | None, str | None]) -> tuple[nbt.Compound, nbt.Compound]:
    return item(pair[0]), item(pair[1])


def redstone_link(s: Structure, pos, facing: str, frequency_pair: tuple, receiver: bool = True):
    """Create redstone link. facing points away from the block it is attached to."""
    first, last = frequency(frequency_pair)
    s.set(pos, "create:redstone_link", {"facing": facing, "powered": False, "receiver": receiver},
          be("create:redstone_link", FrequencyFirst=first, FrequencyLast=last, Transmitter=nbt.Byte(0 if receiver else 1)))
    return s


def linked_typewriter(s: Structure, pos, facing: str, keys: dict[str, tuple]):
    """Simulated linked typewriter. keys: {'w': ('red_dye','lime_dye'), ...}; each held key transmits signal 15
    on its frequency pair. The player right-clicks it to take control (movement keys are captured)."""
    entries = nbt.List[nbt.Compound]()
    for key, pair in keys.items():
        first, second = frequency(pair)
        entries.append(nbt.Compound({"GLFWKey": nbt.Int(GLFW[key] if isinstance(key, str) else key),
                                     "FirstItem": first, "SecondItem": second}))
    s.set(pos, "simulated:linked_typewriter", {"facing": facing, "powered": False},
          be("simulated:linked_typewriter", Keys=entries))
    return s


# ---------------------------------------------------------------- vehicle parts

def wheel_mount(s: Structure, pos, facing: str, tire: str | None = "offroad:tire", suspension: int = 10):
    """Offroad wheel mount. The tire sits on the `facing` side; drive shaft enters from the opposite (back) face.
    Redstone on the top face brakes; redstone on a side face steers toward that side.

    suspension is the mount's scroll value (5-180, game default 10). It must always be written: a Create scroll
    value missing from NBT loads as 0, which is below the minimum and leaves the wheel with no suspension.
    """
    if not 5 <= suspension <= 180:
        raise ValueError("Wheel mount suspension strength must be 5..180")
    fields = {"CurrentStack": item(tire), "ScrollValue": nbt.Int(suspension)}
    s.set(pos, "offroad:wheel_mount", {"facing": facing}, be("offroad:wheel_mount", **fields))
    return s


def portable_engine(s: Structure, pos, facing: str, color: str = "white", fuel: str | None = None, fuel_count: int = 0,
                    infinite: bool = False, reverse: bool = False):
    """Simulated portable engine: 32 RPM on its `facing` side while burning furnace fuel from its single slot.

    Survival builds leave it unfuelled (a schematicannon drops fuel anyway); `infinite` is for lab tests only.
    """
    fields = {"ScrollValue": nbt.Int(1 if reverse else 0)}  # rotation direction (0 clockwise, 1 counter-clockwise)
    if fuel and fuel_count:
        fields["Inventory"] = nbt.Compound({"Items": nbt.List[nbt.Compound]([nbt.Compound({"Slot": nbt.Int(0), **item(fuel, fuel_count)})])})
    if infinite:
        fields["BurnTime"] = nbt.Int(51_840_000)
    s.set(pos, f"simulated:{color}_portable_engine", {"facing": facing, "lit": bool(infinite)},
          be("simulated:portable_engine", **fields))
    return s


def physics_assembler(s: Structure, pos, facing: str, face: str = "floor"):
    s.set(pos, "simulated:physics_assembler", {"face": face, "facing": facing}, be("simulated:physics_assembler"))
    return s


def seat(s: Structure, pos, color: str = "red"):
    s.set(pos, f"create:{color}_seat")
    return s


def super_glue(s: Structure, start, end):
    """Create super glue covering the inclusive block box start..end (a template entity). The Physics Assembler
    spreads through glued neighbours, so one box over the whole vehicle selects every block."""
    x0, y0, z0 = start
    x1, y1, z1 = (e + 1 for e in end)
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    rel = lambda v: nbt.List[nbt.Double]([nbt.Double(c) for c in v])
    s.entity((cx, y0, cz), nbt.Compound({"id": nbt.String("create:super_glue"),
                                         "From": rel((x0 - cx, 0.0, z0 - cz)), "To": rel((x1 - cx, y1 - y0, z1 - cz))}))
    return s
