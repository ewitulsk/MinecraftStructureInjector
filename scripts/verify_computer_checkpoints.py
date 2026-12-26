"""Capture a running controller, remove authored startup, and cold-place its checkpoint."""
import importlib.util, io, json, time, zipfile
from pathlib import Path
import nbtlib as nbt
from structurelab.builder import Structure
from structurelab.computer import terminal, redstone_link_interface
from structurelab.server import rpc
from structurelab.vehicle import submit, clear_bodies

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/computer-rover'
spec = importlib.util.spec_from_file_location('rover', ROOT / 'examples/computer_rover.py')
rover = importlib.util.module_from_spec(spec); spec.loader.exec_module(rover)
POINT = (1,1,1)

def status():
    return next(iter(rpc('computer_status', positions=[POINT]).values()))

def capture():
    return nbt.parse_nbt(next(iter(rpc('block_entities', positions=[POINT]).values())))

def disk(tag):
    with zipfile.ZipFile(io.BytesIO(bytes(int(v)&255 for v in tag['diskImage']))) as image:
        return {name: image.read(name) for name in image.namelist() if not name.endswith('/')}

def main():
    global POINT
    OUT.mkdir(parents=True, exist_ok=True)
    clear_bodies(); rpc('tick', action='freeze')
    s = Structure((4,3,3))
    terminal(s, POINT, {'drive.py': rover.PROGRAM}, startup='python drive.py')
    redstone_link_interface(s, (2,1,1))
    source = OUT / 'checkpoint-source.nbt'; s.save(source); submit(str(source))
    rpc('tick', action='unfreeze')
    deadline = time.monotonic()+15
    while time.monotonic()<deadline:
        time.sleep(.15); tag = capture(); files = disk(tag)
        if '.ecm/checkpoints/rover.json' in files: break
    saved = json.loads(files['.ecm/checkpoints/rover.json'])
    manifest = json.loads(files['.ecm/runtime.json'])
    assert manifest['jobs'] and manifest['jobs'][0]['command'] == 'python drive.py', manifest
    assert saved['phase'] == 'stop' and 0 < saved['remaining'] < 12, saved
    original_id = status()['id']
    # Use only the automatically captured run manifest. This is a copied schematic,
    # including the old identity and binding, so placement must fork its storage.
    tag['startupCommand'] = nbt.String('')
    copied_structure = Structure((6,3,3))
    block, properties, _ = s.blocks[POINT]
    copied_structure.set((3,1,1), block, properties, tag)
    redstone_link_interface(copied_structure, (4,1,1))
    copied = OUT / 'checkpoint-copy.nbt'; copied_structure.save(copied)
    rpc('command', command='setblock 1 -59 1 minecraft:air')
    time.sleep(2)  # Time spent unplaced must not expire the saved timer.
    submit(str(copied))
    POINT = (3,1,1)
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        time.sleep(.15); restored=capture(); after=disk(restored)
        checkpoint=json.loads(after.get('.ecm/checkpoints/rover.json', b'{}'))
        diagnostics=status()
        channels=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[(4,1,1)]).values()))).get('link',{}).get('channels',[])
        if diagnostics['worker_alive'] and channels and int(channels[0]['output'])==15: break
    assert diagnostics['id'] != original_id, diagnostics
    assert diagnostics['worker_alive'] and diagnostics['peripherals']==['right'], diagnostics
    assert not diagnostics['error'], diagnostics
    assert int(channels[0]['output'])==15, 'Saved stop phase was not applied'
    assert checkpoint['phase']==saved['phase'] and checkpoint['cycles']==saved['cycles'], checkpoint
    assert 0 < checkpoint['remaining'] <= saved['remaining'], checkpoint
    assert saved['remaining']-checkpoint['remaining'] < 2, 'Timer advanced while unplaced'
    assert str(restored['startupCommand'])=='', 'Manual startup was restored'
    receipt=dict(status='PASS',automatic_manifest=True,manual_startup='',saved=saved,restored=checkpoint,
                 unplaced_seconds=2,identity_forked=True,peripherals_ready=True,diagnostics=diagnostics)
    (OUT/'checkpoints.json').write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))

if __name__=='__main__': main()
