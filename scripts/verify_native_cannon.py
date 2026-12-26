"""Real survival schematicannon test: missing modules must stop the cannon, then be consumed."""
from pathlib import Path
import shutil, time, json, nbtlib as nbt
from structurelab.builder import Structure
from structurelab.computer import terminal
from structurelab.server import rpc, connection_path
from structurelab.vehicle import clear_bodies
ROOT = Path(__file__).resolve().parents[1]

def command(text):
    result = rpc('command', command=text)
    if result['result'] < 1: raise AssertionError(result)
    return result

def tag(pos):
    return nbt.parse_nbt(next(iter(rpc('block_entities', positions=[pos], absolute=True).values())))

def main():
    clear_bodies(); rpc('tick', action='freeze')
    game = connection_path.parents[1]
    s = Structure((1,1,1)); terminal(s,(0,0,0), {'proof.bin': b'native cannon'}, powered=False)
    s.blocks[(0,0,0)][2]['modules'] = nbt.Compound({'bays': nbt.Int(3), 'slots': nbt.List[nbt.Compound]([
        nbt.Compound({'id': nbt.String('evanscomputermod:redstone_link_module'), 'count': nbt.Int(1)}), nbt.Compound(),
        nbt.Compound({'id': nbt.String('evanscomputermod:redstone_link_module'), 'count': nbt.Int(1)}), nbt.Compound()])})
    schematic = game / 'schematics/uploaded/portable/terminal.nbt'; schematic.parent.mkdir(parents=True, exist_ok=True); s.save(schematic)
    target=(16,-59,0); cannon=(13,-59,0); chest=(13,-59,1)
    rpc('command', command='fill 13 -59 0 17 -57 2 minecraft:air')
    command('setblock 13 -59 0 create:schematicannon')
    command('setblock 13 -59 1 minecraft:chest')
    command('data merge block 13 -59 1 {Items:[{Slot:0b,id:"evanscomputermod:terminal_block",count:1},{Slot:1b,id:"evanscomputermod:module_expansion_card",count:2}]}')
    command('data merge block 13 -59 0 {Inventory:{Size:5,Items:[{Slot:0,id:"create:schematic",count:1,components:{"create:schematic_owner":"portable","create:schematic_file":"terminal.nbt","create:schematic_anchor":[16,-59,0],"create:schematic_deployed":true}}]}}')
    command('data merge block 13 -59 0 {State:"RUNNING",RemainingFuel:100}')
    rpc('tick', action='unfreeze'); time.sleep(1)
    command('data merge block 13 -59 0 {State:"RUNNING"}')
    time.sleep(2)
    before = tag(cannon)
    assert 'missing' in str(before.get('Status','')).lower(), before
    assert before.get('MissingItem',{}).get('id') == 'evanscomputermod:redstone_link_module', before
    command('data modify block 13 -59 1 Items append value {Slot:2b,id:"evanscomputermod:redstone_link_module",count:2}')
    deadline=time.monotonic()+15
    placed=None
    while time.monotonic()<deadline:
        values=rpc('block_entities',positions=[target],absolute=True)
        if values: placed=nbt.parse_nbt(next(iter(values.values()))); break
        time.sleep(.2)
    assert placed is not None, tag(cannon)
    assert int(placed['modules']['bays'])==3
    assert sum(int(i.get('count',0)) for i in placed['modules']['slots'])==2
    assert int(placed['wasRunning'])==0
    assert not list(tag(chest).get('Items',[])), 'Cannon did not consume terminal, cards and modules'
    receipt={'status':'PASS','native_survival_cannon':True,'missing_modules_blocked':True,'cards_consumed':2,'modules_consumed':2,'off_preserved':True}
    out=ROOT/'artifacts/computer-rover/cannon.json'; out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))
if __name__=='__main__': main()
