"""Finish the last big/complex parcels one-by-one, one epoch per reduceRegion (fits memory)."""
import os
import json, socket, ee
from pathlib import Path
socket.setdefaulttimeout(150)
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
HERE = Path(__file__).resolve().parent
OUT = str(HERE / 'epoch8k.json')
out = json.load(open(OUT))
gj = json.load(open(HERE / 'perennials.geojson'))
miss = [f for f in gj['features'] if f['properties']['pid'] not in out]
print('finishing', len(miss), 'stragglers')

def mask_ndvi(nir, red):
    def f(im):
        qa = im.select('QA_PIXEL')
        clear = qa.bitwiseAnd(1 << 1).eq(0).And(qa.bitwiseAnd(1 << 3).eq(0)).And(qa.bitwiseAnd(1 << 4).eq(0))
        sr = im.select([nir, red]).multiply(0.0000275).add(-0.2)
        return sr.normalizedDifference([nir, red]).rename('ndvi').updateMask(clear).updateMask(sr.select(0).gte(-1))
    return f
L57 = ee.ImageCollection('LANDSAT/LT05/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LE07/C02/T1_L2'))
L89 = ee.ImageCollection('LANDSAT/LC08/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_L2'))
def comp(y0, y1):
    a = L57.filterDate(f'{y0}-04-01', f'{y1}-11-30').map(mask_ndvi('SR_B4', 'SR_B3'))
    b = L89.filterDate(f'{y0}-04-01', f'{y1}-11-30').map(mask_ndvi('SR_B5', 'SR_B4'))
    return a.merge(b).median()
A, B, C = comp(1985, 1993), comp(2004, 2010), comp(2018, 2024)

for i, f in enumerate(miss):
    pid = f['properties']['pid']; g = ee.Geometry(f['geometry'])
    rec = {}
    for key, comp_img in (('a', A), ('b', B), ('c', C)):
        try:
            rec[key] = comp_img.reduceRegion(ee.Reducer.mean(), g, 90).get('ndvi').getInfo()
        except Exception as e:
            rec[key] = None
    out[pid] = rec
    json.dump(out, open(OUT, 'w'))
    print(f'{i+1}/{len(miss)} {pid} -> {rec}', flush=True)
print('done. total stored:', len(out))
