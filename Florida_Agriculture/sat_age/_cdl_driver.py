"""Driver: annual NDVI trajectory for bracket parcels, chunk-by-chunk via subprocess with hard timeout.
A hung GEE getInfo is OS-killed at the timeout and that chunk is skipped -> never wedges. Checkpoints."""
import json, subprocess, os, time, sys
from pathlib import Path
PY = 'python'
D = str(Path(__file__).resolve().parent)
IN = sys.argv[2] if len(sys.argv) > 2 else f'{D}/cdl_target.geojson'
OUT = sys.argv[3] if len(sys.argv) > 3 else f'{D}/cdl_lowconf.json'
feats = json.load(open(IN))['features']
out = json.load(open(OUT)) if os.path.exists(OUT) else {}
CH = 6
START = time.time(); BUDGET = int(sys.argv[1]) if len(sys.argv) > 1 else 600
for k in range(0, len(feats), CH):
    chunk = [f for f in feats[k:k+CH] if f['properties']['pid'] not in out]
    if not chunk:
        continue
    if time.time() - START > BUDGET:
        print('budget reached', flush=True); break
    json.dump({'type': 'FeatureCollection', 'features': chunk}, open(f'{D}/_cchk.geojson', 'w'))
    try:
        subprocess.run([PY, f'{D}/_cdl_one.py', f'{D}/_cchk.geojson', f'{D}/_cchk_out.json'],
                       timeout=120, check=True, capture_output=True)
        out.update(json.load(open(f'{D}/_cchk_out.json')))
    except Exception as e:
        for f in chunk:
            out[f['properties']['pid']] = {}     # skip a bad/hung chunk (empty -> reclassified conservatively)
        print(f'chunk@{k} SKIP ({type(e).__name__})', flush=True)
    json.dump(out, open(OUT, 'w'))
    print(f'{len(out)}/{len(feats)}', flush=True)
print('done', len(out))
