"""EvansComputerMod portable image v1 authoring (MC 1.21.1).

Bundled programs remain on the mod's /bin mount. Only writable disk files belong in the image.
No computer UUID or origin binding is authored: each placement receives a fresh identity.
"""
from __future__ import annotations
import base64
import io
import zipfile
import re
import nbtlib as nbt
from .builder import Structure
from .create import be


def disk_image(files: dict[str, bytes | str]) -> str:
    if len(files) > 4096:
        raise ValueError("At most 4096 files")
    if len({n.casefold() for n in files}) != len(files):
        raise ValueError("Case-colliding disk paths are unsupported")
    output = io.BytesIO()
    spellings = {}
    total = 0
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            if (not name or name.startswith("/") or "\\" in name or ":" in name
                    or any(p in ("", ".", "..") or p.endswith((".", " ")) or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", p) or any(ord(c)<32 or c in '<>"|?*' for c in p) for p in name.split("/"))):
                raise ValueError(f"Invalid disk path: {name}")
            data = data.encode("utf-8") if isinstance(data, str) else bytes(data)
            parts = name.split('/')
            for count in range(1, len(parts) + 1):
                prefix = '/'.join(parts[:count])
                previous = spellings.setdefault(prefix.casefold(), prefix)
                if previous != prefix:
                    raise ValueError("Case-colliding disk paths are unsupported")
            total += len(data)
            if total > 8 * 1024 * 1024:
                raise ValueError("Disk exceeds 8 MiB")
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    if output.tell() > 2 * 1024 * 1024:
        raise ValueError("Compressed image exceeds 2 MiB")
    return base64.b64encode(output.getvalue()).decode("ascii")


def terminal(s: Structure, pos, files: dict[str, bytes | str], *, facing="north", powered=True, startup="", boot_service=False):
    if "\n" in startup or "\r" in startup or len(startup) > 4096:
        raise ValueError("Startup must be one shell command, at most 4096 characters")
    s.set(pos, "evanscomputermod:terminal_block", {"facing": facing},
          be("evanscomputermod:terminal_block_entity", imageVersion=nbt.Int(1),
             diskImage=nbt.ByteArray([b if b < 128 else b - 256 for b in base64.b64decode(disk_image(files))]), startupCommand=nbt.String(startup),
             wasRunning=nbt.Byte(bool(powered)), bootService=nbt.Byte(bool(boot_service)), wasmModule=nbt.String("terminal_os"),
             wasmFunction=nbt.String("main"), characterMode=nbt.Byte(1)))
    return s


def redstone_link_interface(s: Structure, pos):
    return s.set(pos, "evanscomputermod:redstone_link_interface",
                 block_entity=be("evanscomputermod:redstone_link_interface"))
