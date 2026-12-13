"""NAIP contact sheets for a validation geojson: rows=parcels (labeled with assigned class/age),
cols=NAIP years. For blind-ish visual check of assigned age vs NAIP-observed establishment."""
import os
import json, sys, urllib.request, io, ee
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.image as mpimg
ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])
gj = json.load(open(sys.argv[1]))
feats = gj['features']
NAIP = ee.ImageCollection("USDA/NAIP/DOQQ")
YEARS = [2005, 2010, 2013, 2017, 2021, 2023]
GROUP = 4
for gi in range(0, len(feats), GROUP):
    grp = feats[gi:gi+GROUP]
    fig, axes = plt.subplots(len(grp), len(YEARS), figsize=(2.2*len(YEARS), 2.5*len(grp)))
    if len(grp) == 1:
        axes = [axes]
    for r, f in enumerate(grp):
        geom = ee.Geometry(f['geometry']); region = geom.buffer(25).bounds()
        outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(geom)]), 1, 2)
        for ci, y in enumerate(YEARS):
            ax = axes[r][ci] if len(grp) > 1 else axes[ci]
            img = NAIP.filterBounds(geom).filterDate(f'{y-1}-06-01', f'{y+1}-06-01').mosaic().clip(region)
            vis = img.visualize(bands=['R', 'G', 'B'], min=0, max=255).blend(outline.visualize(palette=['ff0000'], min=0, max=1))
            try:
                arr = mpimg.imread(io.BytesIO(urllib.request.urlopen(vis.getThumbURL({'region': region, 'dimensions': 250, 'format': 'png'})).read()), format='png')
                ax.imshow(arr)
            except Exception:
                ax.text(0.5, 0.5, 'na', ha='center')
            ax.set_xticks([]); ax.set_yticks([])
            if r == 0:
                ax.set_title(str(y), fontsize=10)
            if ci == 0:
                p = f['properties']
                ax.set_ylabel(f"{p['klass']}\n{p['crop']} {p['acres']}ac\nassigned: {p['age']}", fontsize=7.5, rotation=0, ha='right', va='center', labelpad=48)
        print('row', f['properties']['pid'], f['properties']['klass'], 'done', flush=True)
    fig.suptitle(f"NAIP validation contact sheet {gi//GROUP+1} (red=parcel)", fontsize=12)
    plt.tight_layout()
    plt.savefig(Path(__file__).resolve().parent / f"val_sheet_{gi//GROUP+1}.png", dpi=110, bbox_inches='tight')
    plt.close()
    print('saved val_sheet_%d.png' % (gi//GROUP+1), flush=True)
