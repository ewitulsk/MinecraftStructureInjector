"""A partial schematic waits for its required interface before replaying its saved controller."""
import base64, io, json, time, zipfile
from pathlib import Path
import nbtlib as nbt
from structurelab.builder import Structure
from structurelab.server import rpc
from structurelab.vehicle import clear_bodies, submit

def main():
    out=Path(__file__).resolve().parents[1]/'artifacts/computer-rover'
    rpc('tick',action='unfreeze'); clear_bodies()
    saved=nbt.load(out/'computer_rover_captured.nbt')
    terminal=next(b for b in saved['blocks'] if 'nbt' in b and str(b['nbt'].get('id',''))=='evanscomputermod:terminal_block_entity')
    tag=terminal['nbt']; assert str(tag['requiredPeripherals'])=='right' and str(tag['startupCommand'])==''
    s=Structure((6,3,3)); s.set((3,1,1),'evanscomputermod:terminal_block',{'facing':'north'},tag)
    path=out/'partial-controller.nbt'; s.save(path); submit(str(path)); time.sleep(2)
    current=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[(3,1,1)]).values())))
    screen=base64.b64decode(str(current['framebuffer']))
    assert b'ROVER' not in screen, 'Controller ran before its required interface was placed'
    diagnostics=next(iter(rpc('computer_status',positions=[(3,1,1)]).values()))
    assert diagnostics['worker_alive'] and diagnostics['peripherals']==[],diagnostics
    rpc('command',command='setblock 4 -59 1 evanscomputermod:redstone_link_interface')
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        radio=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[(4,1,1)]).values()))).get('link',{}).get('channels',[])
        if radio and int(radio[0]['output'])==15: break
        time.sleep(.1)
    assert radio and int(radio[0]['output'])==15,'Controller did not resume after required interface attached'
    diagnostics=next(iter(rpc('computer_status',positions=[(3,1,1)]).values()))
    assert diagnostics['peripherals']==['right'] and diagnostics['active_count']==1 and not diagnostics['error'],diagnostics
    receipt=dict(status='PASS',partial_build_waited=True,interface_triggered_replay=True,manual_startup='',diagnostics=diagnostics)
    (out/'readiness.json').write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))

if __name__=='__main__': main()
