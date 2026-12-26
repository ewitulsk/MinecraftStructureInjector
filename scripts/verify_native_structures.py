"""Vanilla place-template transforms: local redstone and right-side peripherals survive all 12 transforms."""
from pathlib import Path
import json,time,uuid,nbtlib as nbt
from structurelab.builder import Structure
from structurelab.computer import terminal,redstone_link_interface
from structurelab.server import rpc,connection_path
from structurelab.vehicle import clear_bodies

def main():
    clear_bodies(); rpc('tick',action='freeze')
    s=Structure((3,1,3)); terminal(s,(1,0,1),{'proof':'rotation'},powered=False)
    redstone_link_interface(s,(2,0,1))
    tag=s.blocks[(1,0,1)][2]; tag['imageFacing']=nbt.String('north'); tag['imageMirrored']=nbt.Byte(0)
    tag['redstoneOutput']=nbt.IntArray([1,2,3,4,5,6])
    name='transform_'+uuid.uuid4().hex
    target=connection_path.parents[1]/'saves/structurelab/generated/ecm_test/structures'/ (name+'.nbt')
    target.parent.mkdir(parents=True,exist_ok=True); s.save(target)
    rotations=['none','clockwise_90','180','counterclockwise_90']; mirrors=['none','left_right','front_back']
    fixtures=[]
    # Vanilla structure rotation is about zero; the terminal moves with the structure.
    for i,rotation in enumerate(rotations):
        for j,mirror in enumerate(mirrors):
            anchor=(i*12+30,-59,j*12+30)
            r=rpc('command',command=f'place template ecm_test:{name} {anchor[0]} {anchor[1]} {anchor[2]} {rotation} {mirror}')
            assert r['result']>0,r
            # Scan the small box around the rotation pivot rather than duplicate MC transform math.
            points=[[x,-59,z] for x in range(anchor[0]-3,anchor[0]+4) for z in range(anchor[2]-3,anchor[2]+4)]
            tags=rpc('block_entities',positions=points,absolute=True)
            match=[(k,nbt.parse_nbt(v)) for k,v in tags.items() if 'terminal_block_entity' in v]
            assert len(match)==1,match
            pos=json.loads(match[0][0]); fixtures.append((rotation,mirror,pos))
    rpc('tick',action='unfreeze'); time.sleep(.5)
    receipts=[]; ids=[]
    for rotation,mirror,pos in fixtures:
        status=next(iter(rpc('computer_status',positions=[pos],absolute=True).values()))
        assert status['peripherals']==['right'],status
        tag=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[pos],absolute=True).values())))
        assert int(tag['wasRunning'])==0 and status['instance']==0,status
        values=list(map(int,tag['redstoneOutput']))
        # Front/back/left/right are checked against physical neighbor locations via blockstate facing.
        state=next(iter(rpc('inspect',positions=[pos],absolute=True).values()))
        facing=state.split('facing=')[1].split(',')[0].split(']')[0]
        direction={'north':2,'south':3,'west':4,'east':5}; clockwise={'north':'east','east':'south','south':'west','west':'north'}
        opposite={'north':'south','south':'north','west':'east','east':'west'}
        right=clockwise[facing]; left=opposite[right]
        if mirror!='none': left,right=right,left
        assert [values[0],values[1],values[direction[facing]],values[direction[opposite[facing]]],values[direction[left]],values[direction[right]]]==[1,2,3,4,5,6],(rotation,mirror,state,values)
        ids.append(status['id']); receipts.append({'rotation':rotation,'mirror':mirror,'pos':pos,'right_peripheral':True,'redstone_local_sides':True})
    assert len(set(ids))==12
    out=Path(__file__).resolve().parents[1]/'artifacts/computer-rover/transforms.json';out.write_text(json.dumps({'status':'PASS','native_place_template':True,'transforms':receipts},indent=2)); print('PASS: 12 native structure transforms')
if __name__=='__main__': main()
