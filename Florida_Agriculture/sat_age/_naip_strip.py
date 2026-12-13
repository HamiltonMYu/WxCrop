"""NAIP filmstrip — the labeling instrument.
For a parcel, render 1 m NAIP true-color clips across all available years (2004-2023) so a
human can eyeball the year trees first appear (establishment bracket) or are cleared.
Tests whether visual bracketing at NAIP resolution is even feasible before scaling to a sample."""
import os
import json, urllib.request, io, sys, ee
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.image as mpimg

ee.Initialize(ee.ServiceAccountCredentials(
    os.environ['EE_SERVICE_ACCOUNT'],
    os.environ.get('EE_KEY_PATH', os.path.expanduser('~/.config/ee-key.json'))), project=os.environ['EE_PROJECT'])

HERE = Path(__file__).resolve().parent
GJ = sys.argv[1] if len(sys.argv) > 1 else str(HERE / '_probe_parcels.geojson')
gj = json.load(open(GJ))
NAIP = ee.ImageCollection("USDA/NAIP/DOQQ")
CAND = list(range(2004, 2025))

def strip(feat):
    label = feat['properties']['label']; crop = feat['properties']['crop']
    geom = ee.Geometry(feat['geometry'])
    region = geom.buffer(25).bounds()
    outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(geom)]), 1, 2)  # 2-px red edge
    years = []
    for y in CAND:
        n = NAIP.filterBounds(geom).filterDate(f'{y}-01-01', f'{y}-12-31').size().getInfo()
        if n:
            years.append(y)
    print(f"{label}: NAIP years = {years}")
    ncol = len(years); fig, axes = plt.subplots(1, ncol, figsize=(3.0*ncol, 3.4))
    if ncol == 1: axes = [axes]
    for ax, y in zip(axes, years):
        img = NAIP.filterBounds(geom).filterDate(f'{y}-01-01', f'{y}-12-31').mosaic().clip(region)
        # true-color (older NAIP is 3-band RGB only); trees = textured green with row/shadow pattern
        vis = img.visualize(bands=['R', 'G', 'B'], min=0, max=255)
        vis = vis.blend(outline.visualize(palette=['ff0000'], min=0, max=1, opacity=1))
        url = vis.getThumbURL({'region': region, 'dimensions': 600, 'format': 'png'})
        arr = mpimg.imread(io.BytesIO(urllib.request.urlopen(url).read()), format='png')
        ax.imshow(arr); ax.set_title(str(y), fontsize=10); ax.axis('off')
    fig.suptitle(f"NAIP 1 m true-color (red outline = parcel) — {label}   "
                 f"[orchard = regular dotted/row canopy texture]", fontsize=11)
    plt.tight_layout()
    out = HERE / f"naip_{crop}.png"
    plt.savefig(out, dpi=115, bbox_inches='tight'); plt.close()
    print("  saved", out.split('/')[-1])

for f in gj['features']:
    strip(f)
