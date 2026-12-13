"""County nightly freeze features from PRISM 4 km daily tmin: coldest cell, ag-weighted mean, ag share below cell design temp. Ag weights: FSAID 1 km cells per PRISM cell (via county_domain grid)."""
import glob, json, numpy as np, pandas as pd, rasterio, sys
from pathlib import Path
sys.path.insert(0, "/path/to/WxCrop")
from pyproj import Transformer
from Agents.Weather_Counties import county_domain
HERE = Path(__file__).resolve().parent; PR = HERE / "prism_tmin"
files = sorted(glob.glob(str(PR / "fl_tmin_*.tif"))); dates = pd.to_datetime([f[-12:-4] for f in files])
with rasterio.open(files[0]) as r0: tr = r0.transform; H, Wd = r0.height, r0.width; nod = r0.nodata
features, labels, affine = county_domain(); codes = [f["properties"]["COUNTY"] for f in features]
rows, cols = np.nonzero(labels); x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y); lab = labels[rows, cols]
pc = ((lon - tr.c) / tr.a).astype(int); pr = ((lat - tr.f) / tr.e).astype(int); ok = (pc >= 0) & (pc < Wd) & (pr >= 0) & (pr < H)
# ag mask on the 1 km grid (FSAID), as in the wind-dose builder
try:
    import pyogrio
    from rasterio.features import rasterize
    g = pyogrio.read_dataframe("/path/to/WxCrop/Florida_Agriculture/alg_4326.fgb", columns=["ALG_ID"], read_geometry=True).to_crs(5070)
    ag = rasterize(((geom, 1) for geom in g.geometry), out_shape=labels.shape, transform=affine, fill=0, dtype="uint8")[rows, cols].astype(float)
except Exception as e: print("ag mask fallback", e); ag = np.ones(len(rows))
# per county: list of PRISM cell flat indices with land-cell count and ag-cell count
cell = pr * Wd + pc; CW = {}; CA = {}
for ci, cc in enumerate(codes):
    m = ok & (lab == ci + 1)
    if not m.any(): continue
    u, inv = np.unique(cell[m], return_inverse=True); CW[cc] = (u, np.bincount(inv).astype(float)); CA[cc] = np.bincount(inv, weights=ag[m])
T = np.stack([rasterio.open(f).read(1) for f in files]).reshape(len(files), -1); T[T == nod] = np.nan; T[T < -90] = np.nan
win = dates.month.isin([11, 12, 1, 2, 3]) & (dates.year >= 2004) & (dates.year <= 2024); Tdes = np.nanquantile(T[win], 0.05, axis=0)
out = []
for cc, (u, nland) in CW.items():
    tc = T[:, u]; dep = np.maximum(Tdes[u][None] - tc, 0); aw = CA[cc]; aw = aw / aw.sum() if aw.sum() > 0 else nland / nland.sum(); lw = nland / nland.sum()
    out.append(pd.DataFrame({"date": dates, "county_code": cc, "tmin_cold": np.nanmin(tc, axis=1), "tmin_ag_cold": np.nanmin(np.where(aw[None] > 0, tc, np.nan), axis=1) if (aw > 0).any() else np.nanmin(tc, axis=1), "F_cell_cold": np.nanmax(dep, axis=1),
                             "F_ag_mean": np.nansum(dep * aw[None], axis=1), "F_land_mean": np.nansum(dep * lw[None], axis=1), "ag_frac_exposed": np.nansum((dep > 0) * aw[None], axis=1), "n_cells": len(u)}))
n = pd.concat(out, ignore_index=True); n.to_csv(HERE / "county_nightly_freeze_prism_2003_2026.csv.gz", index=False)
clim = n[n.date.dt.month.isin([11, 12, 1, 2, 3]) & (n.date.dt.year >= 2004) & (n.date.dt.year <= 2024)].groupby("county_code").agg(p05_cold=("tmin_cold", lambda x: x.quantile(0.05)), p05_ag=("tmin_ag_cold", lambda x: x.quantile(0.05))).reset_index(); clim.to_csv(HERE / "county_design_temperature_prism.csv", index=False)
print("rows", len(n), "counties", n.county_code.nunique(), "cells/county median", int(n.groupby("county_code").n_cells.first().median()), "| design temp (coldest cell) median %.1f" % clim.p05_cold.median())
