#!/usr/bin/env python3
"""Hours of parametric sustained wind >= 18 m/s per 1 km cell (same HURDAT2 hourly field as the dose); county p90/mean per storm; county-month max."""
import sys, time, numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, "/path/to/WxCrop/Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/C_censored_rma/pilot_v2"); import build_hurdat_wind_dose as W
from pyproj import Transformer
HERE = Path(__file__).resolve().parent; t0 = time.time()
features, labels, affine = W.county_domain(); rows, cols = np.nonzero(labels)
x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y); lab = labels[rows, cols]
codes = {i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}
storms = W.parse_hurdat(W.HURDAT); bbox_lon, bbox_lat = (lon.min(), lon.max()), (lat.min(), lat.max()); recs = []
for (sid, name), pts in storms.items():
    yr = int(sid[-4:])
    if yr < W.YEARS[0] or yr > W.YEARS[1] or len(pts) < 2: continue
    pts = [p for p in pts if not np.isnan(p.vmax)]
    if len(pts) < 2: continue
    if not [p for p in pts if (bbox_lon[0] - 6 <= p.lon <= bbox_lon[1] + 6) and (bbox_lat[0] - 6 <= p.lat <= bbox_lat[1] + 6)]: continue
    hourly = W.interp_hourly(pts); cellmax = np.zeros(len(rows)); h18 = np.zeros(len(rows)); h25 = np.zeros(len(rows)); closest_t = None; closest_d = np.inf
    for pt in hourly:
        if W.haversine(pt.lon, pt.lat, np.array([np.mean(bbox_lon)]), np.array([np.mean(bbox_lat)]))[0] > W.NEAR_KM + 400: continue
        d = W.haversine(pt.lon, pt.lat, lon, lat); m = d <= W.NEAR_KM
        if not m.any(): continue
        v = W.wind_profile(d[m], W.bearing_quadrant(pt.lon, pt.lat, lon[m], lat[m]), pt) * W.KT
        cellmax[m] = np.maximum(cellmax[m], v); h18[m] += v >= 18; h25[m] += v >= 25
        md = d.mean()
        if md < closest_d: closest_d, closest_t = md, pt.t
    if cellmax.max() < 10: continue
    for lid in np.unique(lab):
        m = lab == lid
        recs.append({"storm_id": sid, "storm_name": name, "loss_ym": closest_t.strftime("%Y-%m"), "county_code": codes[lid], "h18_p90": float(np.quantile(h18[m], .9)), "h18_mean": float(h18[m].mean()), "h25_p90": float(np.quantile(h25[m], .9))})
    print(sid, name, f"max h18_p90 {max(r['h18_p90'] for r in recs if r['storm_id']==sid):.0f} h [{time.time()-t0:.0f}s]", flush=True)
S = pd.DataFrame(recs); S.to_csv(HERE / "storm_county_wind_duration.csv", index=False)
S.groupby(["county_code", "loss_ym"])[["h18_p90", "h18_mean", "h25_p90"]].max().reset_index().to_csv(HERE / "county_month_wind_duration.csv", index=False); print("DONE duration")
