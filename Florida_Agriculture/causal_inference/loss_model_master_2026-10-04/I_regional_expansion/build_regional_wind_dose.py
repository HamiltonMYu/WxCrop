#!/usr/bin/env python3
"""HURDAT2 parametric wind dose for 9 Gulf/Atlantic states on a 5 km grid; county p90 per storm; monthly max."""
import sys, json, time, math, hashlib
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
from rasterio.features import rasterize
from rasterio.transform import from_origin
from pyproj import Transformer
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "C_censored_rma/pilot_v2")); import build_hurdat_wind_dose as W
counties = gpd.read_file(HERE / "sources/gulf_atlantic_counties.gpkg").to_crs(5070)
res = 5000; b = counties.total_bounds
west, south, east, north = [math.floor(b[0] / res) * res, math.floor(b[1] / res) * res, math.ceil(b[2] / res) * res, math.ceil(b[3] / res) * res]
affine = from_origin(west, north, res, res); shape = (int((north - south) / res), int((east - west) / res))
labels = rasterize(((geom, i + 1) for i, geom in enumerate(counties.geometry)), out_shape=shape, transform=affine, fill=0, dtype="uint16")
rows, cols = np.nonzero(labels); x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y); lab = labels[rows, cols]
geoid = {i + 1: g for i, g in enumerate(counties.GEOID)}; cname = {i + 1: n for i, n in enumerate(counties.NAME)}; st = {i + 1: s for i, s in enumerate(counties.STUSPS)}
storms = W.parse_hurdat(W.HURDAT); t0 = time.time(); recs = []; kept = 0
blon, blat = (lon.min(), lon.max()), (lat.min(), lat.max())
for (sid, name), pts in storms.items():
    yr = int(sid[-4:])
    if yr < 2004 or yr > 2024: continue
    pts = [p for p in pts if not np.isnan(p.vmax)]
    if len(pts) < 2 or not any((blon[0] - 6 <= p.lon <= blon[1] + 6) and (blat[0] - 6 <= p.lat <= blat[1] + 6) for p in pts): continue
    hourly = W.interp_hourly(pts); cellmax = np.zeros(len(rows)); closest_t = None; closest_d = np.inf
    for pt in hourly:
        if not (blon[0] - 6 <= pt.lon <= blon[1] + 6 and blat[0] - 6 <= pt.lat <= blat[1] + 6): continue
        d = W.haversine(pt.lon, pt.lat, lon, lat); m = d <= W.NEAR_KM
        if not m.any(): continue
        q = W.bearing_quadrant(pt.lon, pt.lat, lon[m], lat[m]); v = W.wind_profile(d[m], q, pt); cellmax[m] = np.maximum(cellmax[m], v)
        md = d[m].mean()
        if md < closest_d: closest_d, closest_t = md, pt.t
    if cellmax.max() * W.KT < 15: continue
    kept += 1
    hit = np.unique(lab[cellmax * W.KT >= 10])
    for lid in hit:
        m = lab == lid; w = cellmax[m] * W.KT
        recs.append({"storm_id": sid, "storm_name": name, "year": yr, "loss_ym": closest_t.strftime("%Y-%m"), "geoid": geoid[lid], "state": st[lid], "county": cname[lid], "cells": int(m.sum()),
                     "w_h_mean": float(w.mean()), "w_h_p90": float(np.quantile(w, 0.9)), "w_h_max": float(w.max())})
    print(f"{sid} {name} {yr}: counties>=10m/s {len(hit)} [{time.time()-t0:.0f}s]", flush=True)
S = pd.DataFrame(recs); S.to_csv(HERE / "regional_storm_county_wind_dose.csv.gz", index=False, compression="gzip")
M = S.groupby(["geoid", "state", "loss_ym"]).agg(w_h_p90=("w_h_p90", "max"), w_h_mean=("w_h_mean", "max"), w_h_max=("w_h_max", "max"), storms=("storm_id", lambda s: ";".join(sorted(set(s))))).reset_index()
M.to_csv(HERE / "regional_county_month_wind_dose.csv.gz", index=False, compression="gzip")
json.dump({"storms_kept": kept, "grid_res_m": res, "grid_cells": int(len(rows)), "counties": int(len(counties)), "county_months": int(len(M)), "runtime_s": round(time.time() - t0, 1)}, open(HERE / "regional_wind_dose_summary.json", "w"), indent=2)
print("done", len(S), len(M))
