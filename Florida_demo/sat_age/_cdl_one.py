"""USDA CDL class composition per year (2008-2024) for target parcels.
CDL is an annual LABELED crop map that has explicit perennial classes (Blueberries=242, Citrus=72,
Peaches=67, Grapes=69, Pecans=204, Oranges=212, Avocados=215, ...) — so it distinguishes a DECIDUOUS
perennial (blueberry/peach) from an annual row crop, which the NDVI-amplitude method cannot.
Output per parcel: {year: {mode, mode_share, pixels}}. Retaining the modal share prevents a
single dominant class from being mistaken for complete parcel coverage."""
import os
import json, sys, socket, ee
socket.setdefaulttimeout(80)
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
gj = json.load(open(sys.argv[1]))
fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'pid': f['properties']['pid']}) for f in gj['features']])
cdl = ee.ImageCollection('USDA/NASS/CDL')
def yb(y):
    return cdl.filter(ee.Filter.date(f'{y}-01-01', f'{y}-12-31')).first().select('cropland').rename(f'c{y}')
stack = yb(2008)
for y in range(2009, 2025):
    stack = stack.addBands(yb(y))
reducer = ee.Reducer.mode().combine(ee.Reducer.frequencyHistogram(), sharedInputs=True)
rr = stack.reduceRegions(fc, reducer, 30).getInfo()['features']
out = {}
for ft in rr:
    p = ft['properties']; pid = p['pid']
    years = {}
    for y in range(2008, 2025):
        mode = p.get(f'c{y}_mode')
        hist = p.get(f'c{y}_histogram') or {}
        if mode is None:
            continue
        total = sum(float(value) for value in hist.values())
        modal_count = float(hist.get(str(int(mode)), hist.get(int(mode), 0)))
        years[str(y)] = {
            'mode': int(mode),
            'mode_share': (modal_count / total if total else None),
            'pixels': int(round(total)),
        }
    out[pid] = years
json.dump(out, open(sys.argv[2], 'w'))
