"""Prepare a blueprint controller for restart, then prove its new worker answers a checkpoint request."""
import argparse, io, json, time, zipfile
from pathlib import Path
import nbtlib as nbt
from structurelab import vehicle
from structurelab.server import rpc
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'artifacts/computer-rover'

def disk(position):
    tag=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[position],absolute=True).values())))
    with zipfile.ZipFile(io.BytesIO(bytes(int(v)&255 for v in tag['diskImage']))) as image:
        return {name:image.read(name) for name in image.namelist() if not name.endswith('/')}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--reload',action='store_true'); args=ap.parse_args()
    if not args.reload:
        rpc('tick',action='unfreeze')
        body=vehicle.print_toolgun(str(OUT/'computer_rover.excraft'),'computer_restart')
        point=[body.origin[i]-(1,1,0)[i]+(5,3,2)[i] for i in range(3)]
        rpc('command',command='sable paused true')
        rpc('command',command='sable forceload add '+body.uuid)
        time.sleep(1)
        diagnostics=next(iter(rpc('computer_status',positions=[point],absolute=True).values()))
        files=disk(point); request=files['.ecm/checkpoint-request'].decode()
        assert request==files['.ecm/acks/1'].decode(),files.keys()
        before=dict(point=point,body=body.uuid,diagnostics=diagnostics,checkpoint_request=request)
        (OUT/'restart-source.json').write_text(json.dumps(before,indent=2)); print(before); rpc('shutdown'); return
    before=json.loads((OUT/'restart-source.json').read_text()); point=before['point']
    rpc('tick',action='unfreeze'); rpc('command',command='sable paused true')
    deadline=time.monotonic()+25
    while time.monotonic()<deadline:
        found=rpc('computer_status',positions=[point],absolute=True)
        if found:
            diagnostics=next(iter(found.values()))
            if diagnostics['worker_alive'] and diagnostics['peripherals']==['right']:
                files=disk(point)
                request=files.get('.ecm/checkpoint-request',b'').decode()
                if request and request!=before['checkpoint_request'] and request==files.get('.ecm/acks/1',b'').decode(): break
        time.sleep(.15)
    assert diagnostics['id']==before['diagnostics']['id'] and diagnostics['active_count']==1 and not diagnostics['error'], diagnostics
    assert diagnostics['peripherals']==['right'] and request!=before['checkpoint_request'], 'Controller did not cold-replay after restart'
    assert request==files['.ecm/acks/1'].decode(),'New worker did not answer checkpoint request'
    receipt=dict(status='PASS',identity_preserved=True,one_live_worker=True,controller_replayed=True,
                 new_checkpoint_acknowledged=True,before=before,after=diagnostics)
    (OUT/'physics-restart.json').write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))
    rpc('command',command='sable paused false')

if __name__=='__main__': main()
