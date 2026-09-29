"""Hot Sable moves retain one instance and identity; off computers remain off."""
from pathlib import Path
import importlib.util, json, time
import nbtlib as nbt
from structurelab.builder import Structure
from structurelab import create, computer, vehicle
from structurelab.server import rpc
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'artifacts/computer-rover'
spec=importlib.util.spec_from_file_location('rover',ROOT/'examples/computer_rover.py')
rover=importlib.util.module_from_spec(spec); spec.loader.exec_module(rover)
POINT=(2,1,1); ASSEMBLER=(0,1,1)

def inspect(position,absolute=False):
    return next(iter(rpc('computer_status',positions=[position],absolute=absolute).values()))

def main():
    rpc('tick',action='unfreeze'); vehicle.clear_bodies()
    checks=[]
    for powered in (False,True):
        s=Structure((4,3,3)); s.fill((0,0,0),(3,0,2),'yellow_concrete')
        computer.terminal(s,POINT,{'drive.py':rover.PROGRAM},powered=powered,startup='python drive.py' if powered else '')
        computer.redstone_link_interface(s,(3,1,1)); create.physics_assembler(s,ASSEMBLER,'west')
        create.super_glue(s,(0,0,0),(3,1,2))
        source=OUT/'physics-fixture.nbt'; s.save(source); vehicle.submit(str(source)); time.sleep(1.5)
        before=inspect(POINT); assert before['worker_alive']==powered and not before['error'],before
        rpc('create_test',action='physics_toggle',position=[0,-59,1])
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            listed=vehicle.bodies()
            if listed: break
            time.sleep(.1)
        assert len(listed)==1,listed
        body=vehicle.Body(listed[0]['uuid'],tuple(listed[0]['plot_min']))
        moved=inspect(body.plot(POINT),True)
        assert moved['id']==before['id'] and moved['instance']==before['instance'],(before,moved)
        assert moved['active_count']==int(powered) and moved['worker_alive']==powered,moved
        time.sleep(.5)
        rpc('create_test',action='physics_toggle',position=body.plot(ASSEMBLER))
        deadline=time.monotonic()+15
        while time.monotonic()<deadline and vehicle.bodies(): time.sleep(.1)
        assert not vehicle.bodies(),'Physics assembler did not finish disassembly'
        # Native alignment may round the body by one block; locate the restored terminal.
        positions=[[x,y,z] for x in range(-2,7) for y in range(-62,-56) for z in range(-2,6)]
        terminals=rpc('computer_status',positions=positions,absolute=True)
        after=next(v for v in terminals.values() if v['id']==before['id'])
        assert after['instance']==before['instance'] and after['worker_alive']==powered, (before,after)
        assert after['active_count']==int(powered) and not after['error'],after
        checks.append(dict(powered=powered,before=before,assembled=moved,disassembled=after))
        # Remove restored terminals even when native alignment shifted them outside lab submission bounds.
        for p,v in terminals.items():
            coordinates=json.loads(p); rpc('command',command='setblock %d %d %d minecraft:air'%tuple(coordinates))
    receipt=dict(status='PASS',native_physics_assembler=True,hot_instance_retained=True,checks=checks)
    (OUT/'physics.json').write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))

if __name__=='__main__': main()
