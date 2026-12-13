"""gridMET 4 km -> county daily series (FSAID ag-weighted mean; heat also ag p90): P, PET, Tmax, VPD; then rolling deficits. Output county_daily_2003_2026.csv.gz"""
import glob, numpy as np, pandas as pd
from pathlib import Path
from pyproj import Transformer
HERE = Path(__file__).resolve().parent; M = HERE.parent
import sys; sys.path.insert(0, "/path/to/WxCrop"); from Agents.Weather_Counties import county_domain
features, labels, affine = county_domain(); codes = [f["properties"]["COUNTY"] for f in features]
rows, cols = np.nonzero(labels); x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e; lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y); lab = labels[rows, cols]
try:
    import pyogrio; from rasterio.features import rasterize
    g = pyogrio.read_dataframe("/path/to/WxCrop/Florida_Agriculture/alg_4326_fsaid13.fgb", columns=["ALG_ID"], read_geometry=True).to_crs(5070); ag = rasterize(((geom, 1) for geom in g.geometry), out_shape=labels.shape, transform=affine, fill=0, dtype="uint8")[rows, cols].astype(bool)
except Exception as e: print("ag mask fallback", e); ag = np.ones(len(rows), bool)
z0 = np.load(sorted(glob.glob(str(HERE / "gridmet/gridmet_fl_*.npz")))[0]); glat, glon = z0["lat"], z0["lon"]; dlat, dlon = abs(glat[1] - glat[0]), abs(glon[1] - glon[0])
iy = np.round((glat[0] - lat) / dlat).astype(int); ix = np.round((lon - glon[0]) / dlon).astype(int); ok = (iy >= 0) & (iy < len(glat)) & (ix >= 0) & (ix < len(glon))
# per county: ag-cell index lists into the gridMET grid (with multiplicity = 1 km cells)
Wag = {}; Wall = {}
for i, c in enumerate(codes):
    m = (lab == i + 1) & ok; ma = m & ag; sel = ma if ma.sum() >= 20 else m
    Wag[c] = (iy[sel], ix[sel]); Wall[c] = (iy[m], ix[m])
out = []
for f in sorted(glob.glob(str(HERE / "gridmet/gridmet_fl_*.npz"))):
    z = np.load(f); days = pd.to_datetime(z["day"]); P, PET, TX, VPD = z["pr"], z["pet"], z["tmmx"] - 273.15, z["vpd"]
    for c in codes:
        yi, xi = Wag[c]; P_c = P[:, yi, xi]; PET_c = PET[:, yi, xi]; TX_c = TX[:, yi, xi]; VPD_c = VPD[:, yi, xi]
        out.append(pd.DataFrame({"date": days, "county_code": c, "P": np.nanmean(P_c, 1), "PET": np.nanmean(PET_c, 1), "Tmax": np.nanmean(TX_c, 1), "Tmax_p90": np.nanpercentile(TX_c, 90, axis=1), "VPD": np.nanmean(VPD_c, 1), "dd32": np.nanmean(np.maximum(TX_c - 32, 0), 1), "dd35": np.nanmean(np.maximum(TX_c - 35, 0), 1)}))
    print(f.split("/")[-1], flush=True)
d = pd.concat(out, ignore_index=True).sort_values(["county_code", "date"]); d.to_csv(HERE / "county_daily_2003_2026.csv.gz", index=False); print("county-days", len(d), d.date.min().date(), "->", d.date.max().date())
