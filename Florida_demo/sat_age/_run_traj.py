"""Batch GEE parcel-mean annual NDVI for a FeatureCollection of parcels -> JSON.
Checkpoints per year to the output file and resumes (skips years already done for all pids)
so a kill mid-run loses nothing. Optional argv[3]=scale (default 30), argv[4]=budget seconds."""
import os
import json, sys, os, socket, time, ee
socket.setdefaulttimeout(150)
START = time.time(); BUDGET = int(sys.argv[4]) if len(sys.argv) > 4 else 100000
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])

gj = json.load(open(sys.argv[1]))
feats = [ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in gj['features']]
fc = ee.FeatureCollection(feats)

def mask_ndvi(nir, red):
    def f(im):
        qa = im.select('QA_PIXEL')
        clear = (qa.bitwiseAnd(1 << 1).eq(0).And(qa.bitwiseAnd(1 << 3).eq(0)).And(qa.bitwiseAnd(1 << 4).eq(0)))
        sr = im.select([nir, red]).multiply(0.0000275).add(-0.2)
        nd = sr.normalizedDifference([nir, red]).rename('ndvi')
        return nd.updateMask(clear).updateMask(nd.gt(-0.2)).updateMask(nd.lt(1.0))
    return f
L57 = ee.ImageCollection('LANDSAT/LT05/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LE07/C02/T1_L2'))
L89 = ee.ImageCollection('LANDSAT/LC08/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_L2'))

def year_comp(y):
    s, e = f'{y}-04-01', f'{y}-11-30'
    a = L57.filterDate(s, e).map(mask_ndvi('SR_B4', 'SR_B3'))
    b = L89.filterDate(s, e).map(mask_ndvi('SR_B5', 'SR_B4'))
    return a.merge(b).median()

OUT = sys.argv[2]; SCALE = int(sys.argv[3]) if len(sys.argv) > 3 else 30
traj = json.load(open(OUT)) if os.path.exists(OUT) else {f['properties']['pid']: {} for f in gj['features']}
pids = [f['properties']['pid'] for f in gj['features']]
for y in range(1985, 2026):
    if all(str(y) in traj.get(p, {}) or y in traj.get(p, {}) for p in pids):
        continue                       # year already done for all parcels
    if time.time() - START > BUDGET:
        print('budget reached, exiting for resume', flush=True); sys.exit(0)
    for attempt in range(3):
        try:
            rr = year_comp(y).reduceRegions(fc, ee.Reducer.mean().setOutputs(['ndvi']), SCALE).getInfo()['features']
            for ft in rr:
                v = ft['properties'].get('ndvi')
                if v is not None:
                    traj.setdefault(ft['properties']['pid'], {})[y] = round(v, 3)
            break
        except Exception as e:
            print(f'  year {y} attempt {attempt+1}: {str(e)[:60]}', flush=True)
    json.dump(traj, open(OUT, 'w'))    # checkpoint per year
    print('year', y, 'done', flush=True)
print('saved', OUT)
