"""Driver: NAIP visible-texture time series for the 683 undetermined parcels, chunk-by-chunk via subprocess
with hard timeout (OS-kills hung GEE getInfo). Checkpoints to naiptex_lowconf.json; resumes."""
import json, subprocess, os, time, sys
from pathlib import Path
PY_ = 'python'
D = str(Path(__file__).resolve().parent)
IN = sys.argv[2] if len(sys.argv) > 2 else f'{D}/naiptex_target.geojson'
OUT = sys.argv[3] if len(sys.argv) > 3 else f'{D}/naiptex_lowconf.json'
feats = json.load(open(IN))['features']
out = json.load(open(OUT)) if os.path.exists(OUT) else {}
CH = 5
START = time.time(); BUDGET = int(sys.argv[1]) if len(sys.argv) > 1 else 9000
for k in range(0, len(feats), CH):
    chunk = [f for f in feats[k:k+CH] if f['properties']['pid'] not in out]
    if not chunk:
        continue
    if time.time() - START > BUDGET:
        print('budget reached', flush=True); break
    json.dump({'type': 'FeatureCollection', 'features': chunk}, open(f'{D}/_ntchk.geojson', 'w'))
    try:
        subprocess.run([PY_, f'{D}/_naiptex_one.py', f'{D}/_ntchk.geojson', f'{D}/_ntchk_out.json'],
                       timeout=160, check=True, capture_output=True)
        out.update(json.load(open(f'{D}/_ntchk_out.json')))
    except Exception as e:
        for f in chunk:
            out[f['properties']['pid']] = {}
        print(f'chunk@{k} SKIP ({type(e).__name__})', flush=True)
    json.dump(out, open(OUT, 'w'))
    print(f'{len(out)}/{len(feats)}', flush=True)
print('done', len(out))
