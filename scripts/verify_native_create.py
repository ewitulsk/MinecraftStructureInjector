"""Native Create creative packet and bearing contraption lifecycle (running and off)."""
from pathlib import Path
import io, json, time, zipfile
import nbtlib as nbt
from structurelab.builder import Structure
from structurelab.computer import terminal
from structurelab.server import rpc, connection_path
from structurelab.vehicle import clear_bodies, submit

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'artifacts/computer-rover'
TARGET=(20,-58,0); BEARING=(20,-59,0)
PROGRAM="import checkpoint\nwhile True:\n    checkpoint.sleep(0.02)\n"

def command(line):
    result=rpc('command',command=line)
    assert result['result']>=1, result
    return result

def status():
    return next(iter(rpc('computer_status',positions=[TARGET],absolute=True).values()))

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    rpc('tick',action='unfreeze'); clear_bodies(); rpc('tick',action='freeze')
    # Clear previous terminal fixtures and their workers without touching other worlds.
    blank=Structure((1,1,1)); blank.set((0,0,0),'stone'); blank.save(OUT/'blank.nbt'); submit(str(OUT/'blank.nbt'))
    checks=[]
    for powered in (False,True):
        rpc('command',command='fill 20 -59 0 21 -57 0 minecraft:air')
        s=Structure((1,1,1)); terminal(s,(0,0,0),{'service.py':PROGRAM,'proof.bin':b'native creative'},powered=powered,startup='python service.py' if powered else '')
        path=connection_path.parents[1]/'schematics/uploaded/portable/creative.nbt'; path.parent.mkdir(parents=True,exist_ok=True); s.save(path)
        rpc('player',mode='creative',item='')
        rpc('create_test',action='creative_print',stack='{id:"create:schematic",count:1,components:{"create:schematic_owner":"portable","create:schematic_file":"creative.nbt","create:schematic_anchor":[20,-58,0],"create:schematic_deployed":true}}')
        rpc('tick',action='unfreeze'); time.sleep(1)
        before=status(); assert not before['error'], before
        assert before['worker_alive']==powered, before
        command('setblock 20 -59 0 create:mechanical_bearing[facing=up]')
        time.sleep(.3)  # Let the bearing's initial speed-change tick settle before assembly.
        rpc('tick',action='freeze')  # A zero-speed bearing may auto-disassemble on a later kinetic tick.
        rpc('create_test',action='bearing_assemble',position=BEARING)
        assert not rpc('computer_status',positions=[TARGET],absolute=True), 'Source terminal remains in world'
        time.sleep(.1)
        rpc('create_test',action='bearing_disassemble',position=BEARING)
        rpc('tick',action='unfreeze')
        time.sleep(1)
        after=status()
        assert after['id']==before['id'], (before,after)
        assert after['worker_alive']==powered and not after['error'], after
        assert after['active_count']==int(powered), after
        tag=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[TARGET],absolute=True).values())))
        with zipfile.ZipFile(io.BytesIO(bytes(int(v)&255 for v in tag['diskImage']))) as image:
            assert image.read('proof.bin')==b'native creative'
        checks.append(dict(powered=powered,before=before,after=after))
        command('setblock 20 -58 0 minecraft:air')
    receipt=dict(status='PASS',native_creative_packet=True,native_bearing_assembly_disassembly=True,checks=checks)
    (OUT/'native-create.json').write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))

if __name__=='__main__': main()
