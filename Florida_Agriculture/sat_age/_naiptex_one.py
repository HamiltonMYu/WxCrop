"""NAIP visible-band texture (GRVI=(G-R)/(G+R), works for RGB and RGBN years -> record back to 2004) per parcel,
for each NAIP year. Local stdDev of GRVI in ~2 m neighborhood = planted-row structure (orchard/berry/nursery)
vs smooth pasture/bare. Also mean GRVI. Output {pid:{year:{tex,grvi}}}. Short subprocess, hard timeout by driver."""
import os
import json, sys, socket, ee
socket.setdefaulttimeout(85)
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
gj = json.load(open(sys.argv[1]))
YEARS = [2004,2007,2009,2011,2013,2015,2017,2019,2021,2023]
fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in gj['features']])
naip = ee.ImageCollection('USDA/NAIP/DOQQ')
stack = None; valid = []
for y in YEARS:
    im = naip.filterDate(f'{y}-01-01', f'{y}-12-31').filterBounds(fc).mosaic()
    bn = im.bandNames().getInfo()
    if 'G' not in bn or 'R' not in bn:
        continue
    grvi = im.normalizedDifference(['G', 'R']).rename('g')
    tex = grvi.reduceNeighborhood(ee.Reducer.stdDev(), ee.Kernel.square(2)).rename('t')
    m = grvi.addBands(tex).rename([f'g{y}', f't{y}'])
    stack = m if stack is None else stack.addBands(m); valid.append(y)
rr = stack.reduceRegions(fc, ee.Reducer.mean(), 1).getInfo()['features']
out = {}
for ft in rr:
    p = ft['properties']; pid = p['pid']; d = {}
    for y in valid:
        if p.get(f't{y}') is not None:
            d[y] = {'tex': round(p[f't{y}'], 4), 'grvi': round(p[f'g{y}'], 3)}
    out[pid] = d
json.dump(out, open(sys.argv[2], 'w'))
