"""Annual NDVI (1985-2025) for ALL parcels in a small geojson, as a 41-band stack -> one reduceRegions.
Run as a short subprocess with a hard timeout by the driver (survives GEE getInfo hangs)."""
import os
import json, sys, socket, ee
socket.setdefaulttimeout(80)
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
def yb(y):
    s, e = f'{y}-04-01', f'{y}-11-30'
    a = L57.filterDate(s, e).map(mask_ndvi('SR_B4', 'SR_B3'))
    b = L89.filterDate(s, e).map(mask_ndvi('SR_B5', 'SR_B4'))
    return a.merge(b).median().rename(f'y{y}')
stack = yb(1985)
for y in range(1986, 2026):
    stack = stack.addBands(yb(y))
rr = stack.reduceRegions(fc, ee.Reducer.mean(), 60).getInfo()['features']
out = {}
for ft in rr:
    p = ft['properties']; pid = p['pid']
    out[pid] = {y: round(p[f'y{y}'], 3) for y in range(1985, 2026) if p.get(f'y{y}') is not None}
json.dump(out, open(sys.argv[2], 'w'))
