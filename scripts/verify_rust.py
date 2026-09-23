"""Playability and boundary verification for the Rust build, against a running hidden lab.

    python scripts/verify_rust.py artifacts/rust/final/rust.nbt artifacts/rust/final

Places the build without capture, then:
- flood-fills everything a player can reach from the south spawn (walk, 0.6 step, 1.25 jump, falls, ladders)
  and requires zero escapes past the fence line;
- requires every named area the game makes accessible (tower top, chute, both decks, fuel platform,
  pipeline, connecting pipe, derrick floor, ladder base) to be reachable, and walks each route natively;
- repeats the flood fill without jumping, which the game's main routes do not need either.
Writes report.json and reachability.png.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
from structurelab import server  # noqa: E402

SPAWN = [[20, 3, 52]]
# Inside of the fence line (Minecraft coordinates, inclusive).
BOUNDS = dict(bounds_min=[4, 0, 4], bounds_max=[57, 33, 55])
TARGETS = {
    'tower_top': [33, 16, 23], 'ladder_base': [31, 3, 26], 'chute_landing': [29, 14.5, 26],
    'deck_west': [31, 10, 23], 'deck_east': [37, 9, 22], 'fuel_platform': [26, 7.5, 29],
    'pipeline_west': [16, 8, 4], 'pipeline_east': [30, 8, 8], 'connecting_pipe': [40, 9, 16],
    'derrick_floor': [15, 6, 11],
}
JUMP_ONLY = {'fuel_platform'}  # the game's guide: "jump onto it from the tower's middle platform"


def main(nbt: str, out: str):
    out_dir = Path(out).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    job = server.submit_structure(nbt, capture=False)
    while job['state'] not in ('placed', 'failed'):
        time.sleep(0.25); job = server.rpc('job')
    assert job['state'] == 'placed', job
    report = {'placed_seconds': round(time.monotonic() - started, 2), 'revision': job['revision']}
    image, reach = server.analyze_reachability(SPAWN, targets=TARGETS, image_path=str(out_dir / 'reachability.png'), **BOUNDS)
    report['reachable'], report['escapes'] = reach['reachable'], reach['escapes']
    report['escape_samples'] = reach['escape_samples']
    assert reach['escapes'] == 0, reach['escape_samples']
    assert all(t['reached'] for t in reach['targets'].values()), reach['targets']
    [plain] = server.analyze_reachability(SPAWN, targets=TARGETS, jump=False, **BOUNDS)
    report['no_jump'] = {k: v['reached'] for k, v in plain['targets'].items()}
    report['no_jump_escapes'] = plain['escapes']
    assert all(v or k in JUMP_ONLY for k, v in report['no_jump'].items()), report['no_jump']
    report['routes'] = {}
    for name, target in TARGETS.items():
        route = server.verify_route(SPAWN, target, **BOUNDS)
        report['routes'][name] = {k: route.get(k) for k in ('reachable', 'walked', 'points', 'walk')}
        print(name, route['walked'], route['walk'], flush=True)
        assert route['walked'], (name, route.get('stuck'))
    report['seconds'] = round(time.monotonic() - started, 1)
    (out_dir / 'report.json').write_text(json.dumps(report, indent=2))
    print('PASS', json.dumps({k: report[k] for k in ('reachable', 'escapes', 'no_jump_escapes', 'seconds')}))


if __name__ == '__main__':
    main(*sys.argv[1:3])
