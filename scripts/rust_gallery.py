"""Build the Rust gallery from the final capture manifest and verification report (Minecraft images only)."""
from pathlib import Path
import html
import json
import shutil
from PIL import Image

root = Path(__file__).resolve().parents[1]
source = root / 'artifacts/rust/final'
out = root / 'gallery/rust'
final = out / 'final'
final.mkdir(parents=True, exist_ok=True)
job = json.loads((source / 'manifest.json').read_text())
report = json.loads((source / 'report.json').read_text())
cards = []
for c in job['captures']:
    name = Path(c['file']).stem + '.jpg'
    with Image.open(source / c['file']) as im:
        im.thumbnail((1280, 720))
        im.convert('RGB').save(final / name, quality=85, optimize=True)
    label = html.escape(c['label'] + ' / ' + c['angle'])
    cards.append(f'<figure data-label="{label.lower()}"><a href="final/{name}"><img loading="lazy" src="final/{name}" '
                 f'alt="{label}"></a><figcaption>{label}</figcaption></figure>')
verification = out / 'verification'
verification.mkdir(exist_ok=True)
shutil.copy2(source / 'reachability.png', verification / 'reachability.png')
(verification / 'report.json').write_text(json.dumps(report, indent=2))
for sheet in source.glob('review-*.jpg'):
    shutil.copy2(sheet, verification / sheet.name)
walked = sum(1 for r in report['routes'].values() if r['walked'])
(out / 'index.html').write_text(
    '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
    '<title>Rust — Structure Lab</title><style>body{font:16px system-ui;background:#1b1712;color:#f1ebe2;margin:32px}'
    'input{padding:12px;width:min(600px,90%);margin:20px 0;background:#2d261e;color:white;border:1px solid #8a7a66;'
    'border-radius:8px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:20px}'
    'figure{margin:0;background:#2d261e;border-radius:8px;overflow:hidden}img{width:100%;display:block}'
    'figcaption{padding:12px}a{color:#f2b872}</style>'
    '<h1>Rust</h1><p>Call of Duty: Modern Warfare 2 (2009) · Minecraft 1.21.1 · one block per metre · '
    f'{len(job["captures"])} in-game camera angles · {walked}/{len(report["routes"])} key routes walked natively · '
    f'{report["escapes"]} boundary escapes</p><p><a href="README.md">Build and verification notes</a> · '
    '<a href="verification/reachability.png">Reachability map</a></p>'
    '<input id="filter" aria-label="Filter camera views" placeholder="Filter: tower, chute, pipeline, derrick…"><main>'
    + ''.join(cards) +
    '</main><script>document.querySelector("#filter").addEventListener("input",e=>{const q=e.target.value.toLowerCase();'
    'document.querySelectorAll("figure").forEach(f=>f.hidden=!f.dataset.label.includes(q))})</script></html>',
    encoding='utf-8')
print(out / 'index.html')
