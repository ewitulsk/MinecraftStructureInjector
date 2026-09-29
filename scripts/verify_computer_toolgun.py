"""Capture an active rover and print its automatic job/checkpoint as a native Aero blueprint."""
from pathlib import Path
import importlib.util, io, json, math, shutil, time, zipfile
import nbtlib as nbt
from structurelab import vehicle, exports, camera
from structurelab.server import rpc
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'artifacts/computer-rover'
spec=importlib.util.spec_from_file_location('rover',ROOT/'examples/computer_rover.py')
rover=importlib.util.module_from_spec(spec); spec.loader.exec_module(rover)

def main():
    s=rover.build(); source=OUT/'computer_rover.nbt'; s.save(source)
    body=vehicle.assemble(str(source),s.size,structure_min=(1,1,0))
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        tag=nbt.parse_nbt(body.block_entities(rover.TERMINAL)[rover.TERMINAL])
        with zipfile.ZipFile(io.BytesIO(bytes(int(v)&255 for v in tag['diskImage']))) as image:
            files={name:image.read(name) for name in image.namelist() if not name.endswith('/')}
        if '.ecm/checkpoints/rover.json' in files: break
        time.sleep(.2)
    saved=json.loads(files['.ecm/checkpoints/rover.json'])
    manifest=json.loads(files['.ecm/runtime.json']); assert manifest['jobs'], manifest
    tag['startupCommand']=nbt.String('')
    block,props,_=s.blocks[rover.TERMINAL]; s.blocks[rover.TERMINAL]=(block,props,tag)
    captured=OUT/'computer_rover_captured.nbt'; s.save(captured)
    blueprint=exports.toolgun_blueprint(captured,OUT/'computer_rover.excraft','Computer Rover')
    original=rpc('computer_status',positions=[body.plot(rover.TERMINAL)],absolute=True)
    printed=vehicle.print_toolgun(str(blueprint),'computer_rover')
    printed.origin=tuple(printed.origin[i]-(1,1,0)[i] for i in range(3))
    samples=[]
    for _ in range(17):
        interface=nbt.parse_nbt(printed.block_entities(rover.INTERFACE)[rover.INTERFACE])
        channels=interface.get('link',{}).get('channels',[])
        power=int(channels[0]['output']) if channels else None
        samples.append(dict(time=time.monotonic(),pos=printed.state()['pos'],radio=power))
        time.sleep(1)
    diagnostics=next(iter(rpc('computer_status',positions=[printed.plot(rover.TERMINAL)],absolute=True).values()))
    assert diagnostics['worker_alive'] and diagnostics['active_count']==1 and not diagnostics['error'], diagnostics
    assert diagnostics['id']!=next(iter(original.values()))['id'], 'Printed copy kept the original identity'
    assert {0,15}.issubset({s['radio'] for s in samples}), samples
    drive=[]; stop=[]
    for a,b in zip(samples,samples[1:]):
        if a['radio']==b['radio']:
            distance=math.hypot(b['pos'][0]-a['pos'][0],b['pos'][2]-a['pos'][2])
            (drive if a['radio']==0 else stop).append(distance)
    assert drive and stop and max(drive)>.15 and min(stop)<max(drive)/3, samples
    photograph=rpc('camera',**camera.orbit(printed.state()['pos'],13,-35,25),fov=60,hi_res=True)
    receipt=dict(status='PASS',native_toolgun_print=True,automatic_manifest=True,manual_startup='',saved_checkpoint=saved,
                 diagnostics=diagnostics,samples=samples,drive_distances=drive,stop_distances=stop,camera=photograph,
                 body_uuid=printed.uuid,body_origin=printed.origin)
    (OUT/'toolgun.json').write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))

if __name__=='__main__': main()
