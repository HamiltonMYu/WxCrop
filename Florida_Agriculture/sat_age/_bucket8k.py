"""One-time bucketing of the 8k tree parcels by NDVI epoch composites.
A=1985-1993, B=2004-2010, C=2018-2024 growing-season median NDVI per parcel.
Cheaply separates: green in the earliest nine-year epoch (establishment year unknown) vs
recent-greening (was low/bare, now green -> candidate recent planting, needs NAIP dating) vs
declining (green then dropped -> HLB/removal)."""
import os
import json, sys, os, socket, time, ee
from pathlib import Path
BUDGET=900; START=time.time()
socket.setdefaulttimeout(150)   # so a hung GEE request raises instead of waiting forever
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])

HERE = Path(__file__).resolve().parent
gj = json.load(open(HERE / 'perennials.geojson'))
feats_all = gj['features']

def mask_ndvi(nir, red):
    def f(im):
        qa = im.select('QA_PIXEL')
        clear = qa.bitwiseAnd(1 << 1).eq(0).And(qa.bitwiseAnd(1 << 3).eq(0)).And(qa.bitwiseAnd(1 << 4).eq(0))
        sr = im.select([nir, red]).multiply(0.0000275).add(-0.2)
        nd = sr.normalizedDifference([nir, red]).rename('ndvi')
        return nd.updateMask(clear).updateMask(nd.gt(-0.2)).updateMask(nd.lt(1.0))
    return f
L57 = ee.ImageCollection('LANDSAT/LT05/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LE07/C02/T1_L2'))
L89 = ee.ImageCollection('LANDSAT/LC08/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_L2'))
def comp(y0, y1):
    a = L57.filterDate(f'{y0}-04-01', f'{y1}-11-30').map(mask_ndvi('SR_B4', 'SR_B3'))
    b = L89.filterDate(f'{y0}-04-01', f'{y1}-11-30').map(mask_ndvi('SR_B5', 'SR_B4'))
    return a.merge(b).median().rename('ndvi')
A, B, C = comp(1985, 1993), comp(2004, 2010), comp(2018, 2024)
stack = A.rename('a').addBands(B.rename('b')).addBands(C.rename('c'))

OUT = str(HERE / 'epoch8k.json')
out = json.load(open(OUT)) if os.path.exists(OUT) else {}   # resume if partial exists
CH, SCALE, NCH = 1, 90, (len(feats_all)+59)//60
def do_chunk(chunk):
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in chunk])
    return stack.reduceRegions(fc, ee.Reducer.mean(), SCALE).getInfo()['features']
for k in range(0, len(feats_all), CH):
    if time.time()-START>BUDGET:
        print('budget reached, exiting cleanly for resume', flush=True); sys.exit(0)
    chunk = [f for f in feats_all[k:k+CH] if f['properties']['pid'] not in out]
    if not chunk:
        continue
    for attempt in range(3):
        try:
            rr = do_chunk(chunk)
            for ft in rr:
                p = ft['properties']; out[p['pid']] = {'a': p.get('a'), 'b': p.get('b'), 'c': p.get('c')}
            break
        except Exception as e:
            print(f'  chunk {k//CH+1} attempt {attempt+1} failed: {str(e)[:70]}', flush=True)
            if attempt == 2:
                print(f'  chunk {k//CH+1} GIVEN UP', flush=True)
    json.dump(out, open(OUT, 'w'))   # checkpoint after every chunk
    print(f'chunk {k//CH+1}/{NCH} done ({len(out)}/{len(feats_all)} parcels)', flush=True)

# classify
from collections import Counter
cnt = Counter()
for pid, v in out.items():
    a, b, c = v.get('a'), v.get('b'), v.get('c')
    if a is None or c is None:
        cls = 'no_data'
    elif c < 0.4 and (a is None or a < 0.45):
        cls = 'not_green_now'          # cleared/bare/removed now
    elif a is not None and a > 0.42 and c > 0.42 and abs(c-a) < 0.15:
        cls = 'green_epoch_1985_1993'  # evidence in the epoch; not proof of presence in 1985
    elif (b is not None and c - b >= 0.15) or (a is not None and c - a >= 0.18):
        cls = 'recent_greening_NAIP'   # greened up recently -> candidate recent planting, needs NAIP
    elif a is not None and a - c >= 0.15:
        cls = 'declining'              # green then dropped -> HLB/removal
    else:
        cls = 'ambiguous_NAIP'         # unclear -> NAIP
    out[pid]['cls'] = cls
    cnt[cls] += 1
json.dump(out, open(HERE / 'epoch8k.json', 'w'))
print('\n=== bucket distribution (n={}) ==='.format(len(out)))
for k, n in cnt.most_common():
    print(f'  {k:26} {n:>5}  ({100*n/len(out):.1f}%)')
