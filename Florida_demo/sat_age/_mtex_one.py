"""Fast: recent NIR-NDVI texture only (no GLCM) to check if a mapped mature grove still has standing tree-canopy
structure NOW. 3 recent NAIP years. Output {pid:{year:{ndvi,tex}}}. Short subprocess, hard timeout by driver."""
import os
import json, sys, socket, ee
socket.setdefaulttimeout(85)
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
gj = json.load(open(sys.argv[1]))
YEARS = [2019, 2021, 2023]
fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in gj['features']])
naip = ee.ImageCollection('USDA/NAIP/DOQQ')
stack = None; valid = []
for y in YEARS:
    im = naip.filterDate(f'{y}-01-01', f'{y}-12-31').filterBounds(fc).mosaic()
    if 'N' not in im.bandNames().getInfo():
        continue
    ndvi = im.normalizedDifference(['N', 'R']).rename('n')
    tex = ndvi.reduceNeighborhood(ee.Reducer.stdDev(), ee.Kernel.square(2)).rename('t')
    m = ndvi.addBands(tex).rename([f'n{y}', f't{y}'])
    stack = m if stack is None else stack.addBands(m); valid.append(y)
rr = stack.reduceRegions(fc, ee.Reducer.mean(), 1).getInfo()['features']
out = {}
for ft in rr:
    p = ft['properties']; pid = p['pid']; d = {}
    for y in valid:
        if p.get(f't{y}') is not None:
            d[y] = {'ndvi': round(p[f'n{y}'], 3), 'tex': round(p[f't{y}'], 4)}
    out[pid] = d
json.dump(out, open(sys.argv[2], 'w'))
