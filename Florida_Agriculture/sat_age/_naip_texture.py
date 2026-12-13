"""NAIP 1m texture time series per parcel: mean NDVI, local high-frequency texture (stdDev of NDVI in a
~2 m neighborhood = tree-crown/inter-row alternation an orchard has & smooth pasture lacks), parcel-wide
NDVI stdDev. Landsat/CDL 30 m cannot see this structure. Robust to years with no NAIP coverage. {pid:{year:{...}}}."""
import os
import json, sys, socket, ee
socket.setdefaulttimeout(85)
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
gj = json.load(open(sys.argv[1]))
YEARS = [int(y) for y in sys.argv[3].split(',')] if len(sys.argv) > 3 else [2009,2011,2013,2015,2017,2019,2021,2023]
fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in gj['features']])
naip = ee.ImageCollection('USDA/NAIP/DOQQ')
stack = None; valid = []
for y in YEARS:
    im = naip.filterDate(f'{y}-01-01', f'{y}-12-31').filterBounds(fc).mosaic()
    if 'N' not in im.bandNames().getInfo():      # no NIR / no coverage this year -> skip
        continue
    ndvi = im.normalizedDifference(['N', 'R']).rename('v')
    tex = ndvi.reduceNeighborhood(ee.Reducer.stdDev(), ee.Kernel.square(2)).rename('t')
    m = ndvi.addBands(tex).rename([f'v{y}', f't{y}'])
    stack = m if stack is None else stack.addBands(m); valid.append(y)
mean = stack.reduceRegions(fc, ee.Reducer.mean(), 1).getInfo()['features']
std = stack.select([f'v{y}' for y in valid]).reduceRegions(fc, ee.Reducer.stdDev(), 1).getInfo()['features']
sd = {ft['properties']['pid']: ft['properties'] for ft in std}
out = {}
for ft in mean:
    p = ft['properties']; pid = p['pid']; d = {}
    for y in valid:
        if p.get(f'v{y}') is not None:
            d[y] = {'ndvi': round(p[f'v{y}'], 3), 'tex': round(p[f't{y}'], 4),
                    'sstd': round(sd[pid].get(f'v{y}', 0) or 0, 4)}
    out[pid] = d
json.dump(out, open(sys.argv[2], 'w'))
print('done', len(out), 'valid NAIP years:', valid)
