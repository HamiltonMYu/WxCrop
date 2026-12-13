"""Supplementary feature for the conversion problem: WITHIN-YEAR seasonal NDVI amplitude.
Row crops (S. FL winter veg) are green part-year, bare part-year -> high intra-annual amplitude.
Evergreen orchard (citrus/avocado/mango) is green year-round -> low amplitude. The year amplitude
DROPS from high to sustained-low marks the row-crop -> evergreen-orchard establishment that plain
NDVI level (both look 'green') misses. Uses existing Landsat, no new dataset/auth.
Output per parcel per year: {med (full-year median NDVI), amp (p90-p10 within year)}."""
import os
import json, sys, os, socket, time, ee
socket.setdefaulttimeout(150); START = time.time()
BUDGET = int(sys.argv[3]) if len(sys.argv) > 3 else 100000
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
gj = json.load(open(sys.argv[1]))
fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in gj['features']])

def mask_ndvi(nir, red):
    def f(im):
        qa = im.select('QA_PIXEL')
        clear = qa.bitwiseAnd(1 << 1).eq(0).And(qa.bitwiseAnd(1 << 3).eq(0)).And(qa.bitwiseAnd(1 << 4).eq(0))
        sr = im.select([nir, red]).multiply(0.0000275).add(-0.2)
        return sr.normalizedDifference([nir, red]).rename('ndvi').updateMask(clear)
    return f
L57 = ee.ImageCollection('LANDSAT/LT05/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LE07/C02/T1_L2'))
L89 = ee.ImageCollection('LANDSAT/LC08/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_L2'))

def year_stats(y):
    s, e = f'{y}-01-01', f'{y}-12-31'   # FULL year (to catch the bare season of row crops)
    coll = L57.filterDate(s, e).map(mask_ndvi('SR_B4', 'SR_B3')).merge(
           L89.filterDate(s, e).map(mask_ndvi('SR_B5', 'SR_B4')))
    med = coll.median().rename('med')
    p = coll.reduce(ee.Reducer.percentile([10, 90]))
    amp = p.select('ndvi_p90').subtract(p.select('ndvi_p10')).rename('amp')
    return med.addBands(amp)

OUT = sys.argv[2]
out = json.load(open(OUT)) if os.path.exists(OUT) else {f['properties']['pid']: {} for f in gj['features']}
pids = [f['properties']['pid'] for f in gj['features']]
for y in range(1985, 2026):
    if all(str(y) in out.get(p, {}) for p in pids):
        continue
    if time.time() - START > BUDGET:
        print('budget reached, exiting for resume', flush=True); sys.exit(0)
    for attempt in range(3):
        try:
            rr = year_stats(y).reduceRegions(fc, ee.Reducer.mean(), 60).getInfo()['features']
            for ft in rr:
                pr = ft['properties']
                if pr.get('med') is not None:
                    out.setdefault(pr['pid'], {})[str(y)] = {'med': round(pr['med'], 3), 'amp': round(pr.get('amp') or 0, 3)}
            break
        except Exception as ex:
            print('year', y, 'attempt', attempt+1, str(ex)[:50], flush=True)
    json.dump(out, open(OUT, 'w'))
    print('year', y, 'done', flush=True)
print('saved', OUT)
