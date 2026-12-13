"""Driver: process low-conf parcels chunk-by-chunk, each chunk in a SUBPROCESS with a hard timeout.
A hung GEE getInfo is killed by the OS at the timeout and that chunk is skipped (null) -> never wedges."""
import json, subprocess, os, time, sys
from pathlib import Path
PY = 'python'
D = str(Path(__file__).resolve().parent)
feats = json.load(open(f'{D}/lowconf.geojson'))['features']
OUT = f'{D}/amp_lowconf.json'
out = json.load(open(OUT)) if os.path.exists(OUT) else {}
CH = 20
START = time.time(); BUDGET = int(sys.argv[1]) if len(sys.argv) > 1 else 650
for k in range(0, len(feats), CH):
    chunk = [f for f in feats[k:k+CH] if f['properties']['pid'] not in out]
    if not chunk:
        continue
    if time.time() - START > BUDGET:
        print('budget reached', flush=True); break
    json.dump({'type': 'FeatureCollection', 'features': chunk}, open(f'{D}/_chk.geojson', 'w'))
    try:
        subprocess.run([PY, f'{D}/_amp_one.py', f'{D}/_chk.geojson', f'{D}/_chk_out.json'],
                       timeout=170, check=True, capture_output=True)
        out.update(json.load(open(f'{D}/_chk_out.json')))
    except Exception as e:
        for f in chunk:
            out[f['properties']['pid']] = {'ea': None, 'la': None, 'lm': None}   # skip a bad/hung chunk
        print(f'chunk@{k} SKIP ({type(e).__name__})', flush=True)
    json.dump(out, open(OUT, 'w'))
    print(f'{len(out)}/{len(feats)}', flush=True)
print('done', len(out))
