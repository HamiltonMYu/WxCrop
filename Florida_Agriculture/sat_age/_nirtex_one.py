"""Sharper NIR-based texture + row-periodicity (GLCM) for the residual low parcels. NIR NDVI texture is ~2x
stronger than visible GRVI (pilot), and GLCM contrast/entropy capture the periodic tree/bed-row pattern a plain
stdDev misses. Recent NAIP years (NIR era). Output {pid:{year:{ndvi,tex,con,ent}}}."""
import os
import json, sys, socket, ee
socket.setdefaulttimeout(85)
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
gj = json.load(open(sys.argv[1]))
YEARS = [2013, 2015, 2017, 2019, 2021, 2023]
fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in gj['features']])
naip = ee.ImageCollection('USDA/NAIP/DOQQ')
stack = None; valid = []
for y in YEARS:
    im = naip.filterDate(f'{y}-01-01', f'{y}-12-31').filterBounds(fc).mosaic()
    if 'N' not in im.bandNames().getInfo():
        continue
    ndvi = im.normalizedDifference(['N', 'R']).rename('n')
    tex = ndvi.reduceNeighborhood(ee.Reducer.stdDev(), ee.Kernel.square(2)).rename('t')
    gl = ndvi.multiply(100).add(100).toInt().glcmTexture(2)          # GLCM on scaled NDVI
    con = gl.select('n_contrast').rename('c'); ent = gl.select('n_ent').rename('e')
    m = ndvi.addBands([tex, con, ent]).rename([f'n{y}', f't{y}', f'c{y}', f'e{y}'])
    stack = m if stack is None else stack.addBands(m); valid.append(y)
rr = stack.reduceRegions(fc, ee.Reducer.mean(), 1).getInfo()['features']
out = {}
for ft in rr:
    p = ft['properties']; pid = p['pid']; d = {}
    for y in valid:
        if p.get(f't{y}') is not None:
            d[y] = {'ndvi': round(p[f'n{y}'], 3), 'tex': round(p[f't{y}'], 4),
                    'con': round(p.get(f'c{y}') or 0, 2), 'ent': round(p.get(f'e{y}') or 0, 3)}
    out[pid] = d
json.dump(out, open(sys.argv[2], 'w'))
