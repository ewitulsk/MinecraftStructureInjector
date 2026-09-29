"""Live kernel replay through actual WASI pipes/redirection, cwd and environment."""
from pathlib import Path
import io, json, time, zipfile
import nbtlib as nbt
from structurelab.builder import Structure
from structurelab.computer import terminal
from structurelab.server import rpc
from structurelab.vehicle import clear_bodies, submit

def main():
    out=Path(__file__).resolve().parents[1]/'artifacts/computer-rover'
    rpc('tick',action='unfreeze'); clear_bodies()
    command='echo "quoted payload" | cat > "quoted result.txt"'
    environment={'CUSTOM':'portable','PWD':'work'}
    manifest=dict(version=1,cwd='work',environment=environment,jobs=[dict(command=command,cwd='work',environment=environment,background=False)])
    s=Structure((3,3,3)); terminal(s,(1,1,1),{'.ecm/runtime.json':json.dumps(manifest),'work/seed':'exists'})
    path=out/'pipeline.nbt'; s.save(path); submit(str(path))
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        tag=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[(1,1,1)]).values())))
        with zipfile.ZipFile(io.BytesIO(bytes(int(v)&255 for v in tag['diskImage']))) as image:
            files={name:image.read(name) for name in image.namelist() if not name.endswith('/')}
        if files.get('work/quoted result.txt')==b'quoted payload\n': break
        time.sleep(.15)
    assert files.get('work/quoted result.txt')==b'quoted payload\n', files.keys()
    context=json.loads(files['.ecm/launch.json']); assert context['cwd']=='work' and context['environment']['CUSTOM']=='portable',context
    time.sleep(.3)
    tag=nbt.parse_nbt(next(iter(rpc('block_entities',positions=[(1,1,1)]).values())))
    with zipfile.ZipFile(io.BytesIO(bytes(int(v)&255 for v in tag['diskImage']))) as image:
        assert json.loads(image.read('.ecm/runtime.json'))['jobs']==[], 'Finite pipeline stayed in replay manifest'
    receipt=dict(status='PASS',native_wasi_pipe=True,quoted_redirection=True,cwd='work',environment=context['environment'],completed_job_removed=True)
    (out/'pipeline.json').write_text(json.dumps(receipt,indent=2)); print(json.dumps(receipt,indent=2))

if __name__=='__main__': main()
