"""2-epoch seasonal-amplitude reclassifier for the low-confidence (non-citrus 'mature') parcels.
Cheap alternative to 41-yr amplitude: early amplitude (1985-98) tells 'was it ever a row crop'
(high within-window NDVI range) and late amplitude+median (2013-24) tells 'is it an evergreen orchard now'
(green + low range). Row-crop-early + orchard-now = conversion (recent, was wrongly aged >=41).
Chunked + checkpointed like _bucket8k.py. Output per parcel: {ea, la, lm}."""
import os
import json, sys, os, socket, time, signal, ee
socket.setdefaulttimeout(90); START = time.time()
def _alarm(sig, frm): raise TimeoutError('chunk timeout')
signal.signal(signal.SIGALRM, _alarm)
BUDGET = int(sys.argv[3]) if len(sys.argv) > 3 else 100000
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
gj = json.load(open(sys.argv[1])); feats_all = gj['features']; OUT = sys.argv[2]

def mask_ndvi(nir, red):
    def f(im):
        qa = im.select('QA_PIXEL')
        clear = qa.bitwiseAnd(1 << 1).eq(0).And(qa.bitwiseAnd(1 << 3).eq(0)).And(qa.bitwiseAnd(1 << 4).eq(0))
        sr = im.select([nir, red]).multiply(0.0000275).add(-0.2)
        return sr.normalizedDifference([nir, red]).rename('ndvi').updateMask(clear)
    return f
L57 = ee.ImageCollection('LANDSAT/LT05/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LE07/C02/T1_L2'))
L89 = ee.ImageCollection('LANDSAT/LC08/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_L2'))
def epoch(y0, y1, oli):
    band = ('SR_B5', 'SR_B4') if oli else ('SR_B4', 'SR_B3')
    src = L89 if oli else L57
    return src.filterDate(f'{y0}-01-01', f'{y1}-12-31').map(mask_ndvi(*band))   # FULL year -> catch bare season
early = L57.filterDate('1985-01-01', '1998-12-31').map(mask_ndvi('SR_B4', 'SR_B3')).merge(
        L89.filterDate('1985-01-01', '1998-12-31').map(mask_ndvi('SR_B5', 'SR_B4')))
late = L57.filterDate('2013-01-01', '2024-12-31').map(mask_ndvi('SR_B4', 'SR_B3')).merge(
       L89.filterDate('2013-01-01', '2024-12-31').map(mask_ndvi('SR_B5', 'SR_B4')))
def amp(coll):
    p = coll.reduce(ee.Reducer.percentile([10, 90]))
    return p.select('ndvi_p90').subtract(p.select('ndvi_p10'))
stack = (amp(early).rename('ea').addBands(amp(late).rename('la')).addBands(late.median().rename('lm')))

out = json.load(open(OUT)) if os.path.exists(OUT) else {}
CH = 10
for k in range(0, len(feats_all), CH):
    chunk = [f for f in feats_all[k:k+CH] if f['properties']['pid'] not in out]
    if not chunk:
        continue
    if time.time() - START > BUDGET:
        print('budget reached, exiting for resume', flush=True); sys.exit(0)
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in chunk])
    ok = False
    for attempt in range(3):
        try:
            signal.alarm(75)                        # hard interrupt a hung getInfo
            rr = stack.reduceRegions(fc, ee.Reducer.mean(), 60).getInfo()['features']
            signal.alarm(0)
            for ft in rr:
                p = ft['properties']; out[p['pid']] = {'ea': p.get('ea'), 'la': p.get('la'), 'lm': p.get('lm')}
            ok = True; break
        except Exception as e:
            signal.alarm(0)
            print(f'  chunk {k//CH+1} attempt {attempt+1}: {str(e)[:60]}', flush=True)
    if not ok:                                       # skip a bad chunk so it never wedges the run
        for f in chunk:
            out[f['properties']['pid']] = {'ea': None, 'la': None, 'lm': None}
        print(f'  chunk {k//CH+1} SKIPPED (null)', flush=True)
    json.dump(out, open(OUT, 'w'))
    print(f'chunk {k//CH+1} done ({len(out)}/{len(feats_all)})', flush=True)
print('saved', OUT, len(out))
