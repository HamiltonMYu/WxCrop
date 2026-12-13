"""GEE parcel-MEAN annual NDVI trajectory (harmonized Landsat 5/7/8/9, 1985-2025).
Upgrade over the single-point HTTP probe: whole-polygon mean + robust annual median
composite of all clear growing-season scenes. Tests if parcel-mean cleans up the noise
and reveals the establishment ramp."""
import os
import json, ee
from pathlib import Path
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])

HERE = Path(__file__).resolve().parent
gj = json.load(open(HERE / '_probe_parcels.geojson'))
feats = [ee.Feature(ee.Geometry(f['geometry']), {'label': f['properties']['label']}) for f in gj['features']]
fc = ee.FeatureCollection(feats)
labels = [f['properties']['label'] for f in gj['features']]

def mask_ndvi(nir, red):
    def f(im):
        qa = im.select('QA_PIXEL')
        clear = (qa.bitwiseAnd(1 << 1).eq(0)      # dilated cloud
                 .And(qa.bitwiseAnd(1 << 3).eq(0))  # cloud
                 .And(qa.bitwiseAnd(1 << 4).eq(0))) # cloud shadow
        sr = im.select([nir, red]).multiply(0.0000275).add(-0.2)
        nd = sr.normalizedDifference([nir, red]).rename('ndvi')
        return nd.updateMask(clear).updateMask(nd.gt(-0.2)).updateMask(nd.lt(1.0))
    return f

# harmonized: L5/L7 use SR_B4/SR_B3; L8/L9 use SR_B5/SR_B4
L57 = (ee.ImageCollection('LANDSAT/LT05/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LE07/C02/T1_L2')))
L89 = (ee.ImageCollection('LANDSAT/LC08/C02/T1_L2').merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_L2')))

def year_ndvi(y):
    s, e = f'{y}-04-01', f'{y}-11-30'
    a = L57.filterDate(s, e).map(mask_ndvi('SR_B4', 'SR_B3'))
    b = L89.filterDate(s, e).map(mask_ndvi('SR_B5', 'SR_B4'))
    comp = a.merge(b).median()   # robust annual composite over all clear scenes
    # parcel-mean NDVI for all parcels in one call
    return comp.reduceRegions(fc, ee.Reducer.mean().setOutputs(['ndvi']), 30)

years = list(range(1985, 2026))
traj = {lab: {} for lab in labels}
for y in years:
    try:
        fcy = year_ndvi(y).getInfo()['features']
        for ft in fcy:
            lab = ft['properties']['label']; v = ft['properties'].get('ndvi')
            if v is not None:
                traj[lab][y] = v
    except Exception as ex:
        print(f'{y}: err {str(ex)[:60]}')

plt.figure(figsize=(12, 5))
for lab in labels:
    xs = sorted(traj[lab]); ys = [traj[lab][x] for x in xs]
    print(f'{lab}: {len(xs)} yrs -> ' + ' '.join(f'{x}:{traj[lab][x]:.2f}' for x in xs))
    plt.plot(xs, ys, marker='o', ms=4, label=lab)
plt.xlabel('year'); plt.ylabel('parcel-mean growing-season NDVI (median composite)')
plt.title('GEE parcel-MEAN annual NDVI (harmonized Landsat 5/7/8/9)')
plt.legend(); plt.grid(alpha=0.3); plt.ylim(0, 1); plt.tight_layout()
plt.savefig(HERE / 'ndvi_gee.png', dpi=110)
print('saved ndvi_gee.png')
