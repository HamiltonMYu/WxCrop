"""Compute 2-epoch seasonal amplitude (ea, la, lm) for ALL parcels in a small geojson -> json.
Run as a short-lived subprocess with a hard timeout by the driver, so a hung getInfo is OS-killed."""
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
early = L57.filterDate('1985-01-01', '1998-12-31').map(mask_ndvi('SR_B4', 'SR_B3')).merge(
        L89.filterDate('1985-01-01', '1998-12-31').map(mask_ndvi('SR_B5', 'SR_B4')))
late = L57.filterDate('2013-01-01', '2024-12-31').map(mask_ndvi('SR_B4', 'SR_B3')).merge(
       L89.filterDate('2013-01-01', '2024-12-31').map(mask_ndvi('SR_B5', 'SR_B4')))
def amp(coll):
    p = coll.reduce(ee.Reducer.percentile([10, 90]))
    return p.select('ndvi_p90').subtract(p.select('ndvi_p10'))
stack = amp(early).rename('ea').addBands(amp(late).rename('la')).addBands(late.median().rename('lm'))
rr = stack.reduceRegions(fc, ee.Reducer.mean(), 60).getInfo()['features']
out = {ft['properties']['pid']: {'ea': ft['properties'].get('ea'), 'la': ft['properties'].get('la'),
                                 'lm': ft['properties'].get('lm')} for ft in rr}
json.dump(out, open(sys.argv[2], 'w'))
