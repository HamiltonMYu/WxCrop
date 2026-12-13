"""NAIP contact sheets for blind visual labeling: rows=parcels, cols=years."""
import os
import json, urllib.request, io, ee
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.image as mpimg

ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])

HERE = Path(__file__).resolve().parent
gj = json.load(open(HERE / 'sample12.geojson'))
NAIP = ee.ImageCollection("USDA/NAIP/DOQQ")
YEARS = [2005, 2010, 2013, 2017, 2019, 2023]
feats = gj['features']

def panel(ax, geom, region, outline, y):
    img = NAIP.filterBounds(geom).filterDate(f'{y-1}-06-01', f'{y+1}-06-01').mosaic().clip(region)
    vis = img.visualize(bands=['R', 'G', 'B'], min=0, max=255).blend(
          outline.visualize(palette=['ff0000'], min=0, max=1))
    url = vis.getThumbURL({'region': region, 'dimensions': 260, 'format': 'png'})
    try:
        arr = mpimg.imread(io.BytesIO(urllib.request.urlopen(url).read()), format='png')
        ax.imshow(arr)
    except Exception:
        ax.text(0.5, 0.5, 'no img', ha='center')
    ax.set_xticks([]); ax.set_yticks([])

GROUP = 4
for gi in range(0, len(feats), GROUP):
    grp = feats[gi:gi+GROUP]
    fig, axes = plt.subplots(len(grp), len(YEARS), figsize=(2.2*len(YEARS), 2.4*len(grp)))
    if len(grp) == 1:
        axes = [axes]
    for r, f in enumerate(grp):
        geom = ee.Geometry(f['geometry']); region = geom.buffer(25).bounds()
        outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(geom)]), 1, 2)
        for cvi, y in enumerate(YEARS):
            ax = axes[r][cvi]
            panel(ax, geom, region, outline, y)
            if r == 0:
                ax.set_title(str(y), fontsize=11)
            if cvi == 0:
                p = f['properties']
                ax.set_ylabel(f"{p['pid']}\n{p['crop']}\n{p['county']} {p['acres']}ac", fontsize=8, rotation=0, ha='right', va='center', labelpad=38)
        print('row', f['properties']['pid'], 'done')
    fig.suptitle(f"NAIP true-color contact sheet (red=parcel) — sheet {gi//GROUP+1}", fontsize=12)
    plt.tight_layout()
    out = HERE / f"naip_sheet_{gi//GROUP+1}.png"
    plt.savefig(out, dpi=110, bbox_inches='tight'); plt.close()
    print('saved', out.split('/')[-1])
