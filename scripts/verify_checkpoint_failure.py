"""An unresponsive registered checkpoint provider must reject the new snapshot visibly."""
from pathlib import Path
import json, time, nbtlib as nbt
from structurelab.builder import Structure
from structurelab.computer import terminal
from structurelab.server import rpc
from structurelab.vehicle import clear_bodies, submit

def main():
    out=Path(__file__).resolve().parents[1]/'artifacts/computer-rover'
    rpc('tick',action='unfreeze'); clear_bodies()
    s=Structure((3,3,3)); terminal(s,(1,1,1),{'busy.py':"import checkpoint\ncheckpoint.register('busy', lambda: {'saved': True})\nwhile True:\n    pass\n"},startup='python busy.py')
    path=out/'checkpoint-failure.nbt'; s.save(path); submit(str(path)); time.sleep(1)
    tag=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[(1,1,1)]).values())))
    diagnostics=next(iter(rpc('computer_status',positions=[(1,1,1)]).values()))
    assert 'Checkpoint hook failed' in diagnostics['error'], diagnostics
    assert bytes(int(v)&255 for v in tag['diskImage'])==bytes(int(v)&255 for v in s.blocks[(1,1,1)][2]['diskImage']), 'Failed capture replaced the previous valid image'
    rpc('command',command='setblock 1 -59 1 minecraft:air')
    receipt=dict(status='PASS',failed_checkpoint_visible=True,last_valid_image_preserved=True,diagnostics=diagnostics)
    (out/'checkpoint-failure.json').write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))

if __name__=='__main__': main()
