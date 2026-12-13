#!/usr/bin/env python3
"""HURDAT2 parametric sustained-wind dose on the 1 km Florida county grid (policy_v2.json, change 1).
Outputs: storm_county_wind_dose.csv (per storm x county), county_month_wind_dose.csv (max over storms per county-month),
wind_dose_summary.json. Winds are best-track-derived sustained 1-min winds in m/s; not observed gusts."""
from __future__ import annotations
import json, math, re, sys, time, hashlib
from dataclasses import dataclass
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, "/path/to/WxCrop")
from Agents.Weather_Counties import county_domain
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
HURDAT = Path("/path/to/WxCrop/Florida_Agriculture/causal_inference/exposure_pilot_2026-09-05/raw/nhc_hurdat2/hurdat2-1851-2025-02272026.txt")
FSAID = Path("/path/to/WxCrop/Florida_Agriculture/alg_4326.fgb")
YEARS = (2004, 2024); NEAR_KM = 600.0; KT = 0.514444

@dataclass
class Pt:
    t: pd.Timestamp; lat: float; lon: float; vmax: float; radii: dict; rmw_nm: float

def parse_hurdat(path: Path):
    storms = {}; cur = None
    for line in path.read_text().splitlines():
        if line.startswith("AL") or line.startswith("EP") or line.startswith("CP"):
            parts = [p.strip() for p in line.split(",")]; cur = (parts[0], parts[1]); storms[cur] = []; continue
        if cur is None: continue
        p = [x.strip() for x in line.split(",")]
        if len(p) < 8: continue
        t = pd.Timestamp(f"{p[0][:4]}-{p[0][4:6]}-{p[0][6:8]} {p[1][:2]}:{p[1][2:]}")
        lat = float(p[4][:-1]) * (1 if p[4].endswith("N") else -1); lon = float(p[5][:-1]) * (-1 if p[5].endswith("W") else 1)
        vmax = float(p[6]); 
        def f(i): 
            try: v = float(p[i]); return v if v > 0 else np.nan
            except (IndexError, ValueError): return np.nan
        radii = {34: [f(8), f(9), f(10), f(11)], 50: [f(12), f(13), f(14), f(15)], 64: [f(16), f(17), f(18), f(19)]}
        rmw = f(20)
        storms[cur].append(Pt(t, lat, lon, vmax if vmax > 0 else np.nan, radii, rmw))
    return storms

def interp_hourly(pts):
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(round((b.t - a.t).total_seconds() / 3600)))
        for k in range(n):
            w = k / n
            radii = {th: [np.nan if (np.isnan(a.radii[th][q]) and np.isnan(b.radii[th][q])) else np.nanmean([a.radii[th][q], b.radii[th][q]]) if (np.isnan(a.radii[th][q]) or np.isnan(b.radii[th][q])) else a.radii[th][q] * (1 - w) + b.radii[th][q] * w for q in range(4)] for th in (34, 50, 64)}
            rmw = a.rmw_nm if np.isnan(b.rmw_nm) else b.rmw_nm if np.isnan(a.rmw_nm) else a.rmw_nm * (1 - w) + b.rmw_nm * w
            out.append(Pt(a.t + pd.Timedelta(hours=k * 24 * (b.t - a.t).days / n if False else (b.t - a.t).total_seconds() / 3600 * w), a.lat * (1 - w) + b.lat * w, a.lon * (1 - w) + b.lon * w, np.nanmean([a.vmax, b.vmax]) if np.isnan(a.vmax) or np.isnan(b.vmax) else a.vmax * (1 - w) + b.vmax * w, radii, rmw))
    out.append(pts[-1]); return out

def haversine(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))

def bearing_quadrant(lon_c, lat_c, lon, lat):
    dlon = np.radians(lon - lon_c); lat1, lat2 = np.radians(lat_c), np.radians(lat)
    x = np.sin(dlon) * np.cos(lat2); y = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(dlon)
    brg = (np.degrees(np.arctan2(x, y)) + 360) % 360
    return (brg // 90).astype(int)  # 0 NE, 1 SE, 2 SW, 3 NW

def wind_profile(d_km, quad, pt: Pt):
    """Sustained wind (kt) at distance d for cells; piecewise-monotone interpolation through quadrant radii."""
    vmax = pt.vmax
    rmw_km = pt.rmw_nm * 1.852 if not np.isnan(pt.rmw_nm) else 51.6 * math.exp(-0.0223 * vmax + 0.0281 * abs(pt.lat))  # Willoughby & Rahn 2004
    out = np.zeros_like(d_km)
    for q in range(4):
        m = quad == q
        if not m.any(): continue
        pts = [(rmw_km, vmax)]
        for th in (64, 50, 34):
            r = pt.radii[th][q]
            if not np.isnan(r) and vmax > th and r * 1.852 > pts[-1][0]: pts.append((r * 1.852, float(th)))
        rs = np.array([p[0] for p in pts]); vs = np.array([p[1] for p in pts])
        d = d_km[m]
        v = np.interp(d, rs, vs)                                   # between knots: linear
        inner = d < rs[0]; v[inner] = vmax * np.sqrt(np.clip(d[inner] / rs[0], 0, 1))
        outer = d > rs[-1]; v[outer] = vs[-1] * np.sqrt(rs[-1] / d[outer])
        out[m] = v
    return out

def main():
    t0 = time.time()
    features, labels, affine = county_domain()
    rows, cols = np.nonzero(labels)
    x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
    lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y)
    lab = labels[rows, cols]
    codes = {i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}; names = {i + 1: f["properties"].get("NAME", "") for i, f in enumerate(features)}
    # FSAID agricultural mask on the same grid (static 2023; sensitivity weight only)
    try:
        import pyogrio
        from rasterio.features import rasterize
        from shapely.ops import transform as shp_transform
        from shapely.geometry import shape
        g = pyogrio.read_dataframe(FSAID, columns=["ALG_ID"], read_geometry=True)
        g = g.to_crs(5070)
        ag = rasterize(((geom, 1) for geom in g.geometry), out_shape=labels.shape, transform=affine, fill=0, dtype="uint8")
        agw = ag[rows, cols].astype(float); ag_note = f"FSAID polygons rasterized to 1 km (cell center inside): {int(agw.sum())} ag cells of {len(agw)}"
    except Exception as e:
        agw = np.ones(len(rows)); ag_note = f"FSAID mask unavailable ({e!r}); ag-weighted = area mean"
    storms = parse_hurdat(HURDAT)
    bbox_lon, bbox_lat = (lon.min(), lon.max()), (lat.min(), lat.max())
    recs = []; kept = 0
    for (sid, name), pts in storms.items():
        yr = int(sid[-4:])
        if yr < YEARS[0] or yr > YEARS[1] or len(pts) < 2: continue
        pts = [p for p in pts if not np.isnan(p.vmax)]
        if len(pts) < 2: continue
        # quick proximity filter on raw points to the Florida bbox
        near = [p for p in pts if (bbox_lon[0] - 6 <= p.lon <= bbox_lon[1] + 6) and (bbox_lat[0] - 6 <= p.lat <= bbox_lat[1] + 6)]
        if not near: continue
        hourly = interp_hourly(pts)
        cellmax = np.zeros(len(rows)); closest_t = None; closest_d = np.inf
        for pt in hourly:
            dc = haversine(pt.lon, pt.lat, np.array([np.mean(bbox_lon)]), np.array([np.mean(bbox_lat)]))[0]
            if dc > NEAR_KM + 400: continue
            d = haversine(pt.lon, pt.lat, lon, lat)
            m = d <= NEAR_KM
            if not m.any(): continue
            q = bearing_quadrant(pt.lon, pt.lat, lon[m], lat[m])
            v = wind_profile(d[m], q, pt)
            cellmax[m] = np.maximum(cellmax[m], v)
            md = d.mean()
            if md < closest_d: closest_d, closest_t = md, pt.t
        if cellmax.max() * KT < 10: continue
        kept += 1
        for lid in np.unique(lab):
            m = lab == lid; w = cellmax[m] * KT
            aw = agw[m]
            recs.append({"storm_id": sid, "storm_name": name, "year": yr, "closest_time": closest_t, "loss_ym": closest_t.strftime("%Y-%m"),
                         "county_code": codes[lid], "county": names[lid], "cells": int(m.sum()), "ag_cells": int(aw.sum()),
                         "w_h_mean": float(w.mean()), "w_h_p90": float(np.quantile(w, 0.9)), "w_h_max": float(w.max()),
                         "w_h_agw": float(np.average(w, weights=aw)) if aw.sum() > 0 else float("nan"),
                         "frac_cells_ge_33ms": float((w >= 33).mean()), "frac_cells_ge_18ms": float((w >= 18).mean())})
        print(f"{sid} {name} {yr}: county p90 max {max(r['w_h_p90'] for r in recs if r['storm_id']==sid):.1f} m/s  [{time.time()-t0:.0f}s]", flush=True)
    S = pd.DataFrame(recs); S.to_csv(HERE / "storm_county_wind_dose.csv", index=False)
    M = S.groupby(["county_code", "loss_ym"]).agg(w_h_mean=("w_h_mean", "max"), w_h_p90=("w_h_p90", "max"), w_h_max=("w_h_max", "max"), w_h_agw=("w_h_agw", "max"),
                                                  frac_cells_ge_33ms=("frac_cells_ge_33ms", "max"), storms=("storm_id", lambda s: ";".join(sorted(set(s))))).reset_index()
    M.to_csv(HERE / "county_month_wind_dose.csv", index=False)
    json.dump({"hurdat_sha256": hashlib.sha256(HURDAT.read_bytes()).hexdigest(), "years": YEARS, "storms_kept": kept, "near_km": NEAR_KM, "grid_cells": int(len(rows)), "ag_mask": ag_note,
               "profile": "monotone interpolation through (RMW,Vmax),(R64,64),(R50,50),(R34,34) kt; inside RMW Vmax*sqrt(d/RMW); beyond outermost radius V*sqrt(R/d); RMW from HURDAT2 else Willoughby&Rahn 2004",
               "county_months": int(len(M)), "runtime_s": round(time.time() - t0, 1)}, open(HERE / "wind_dose_summary.json", "w"), indent=2)
    print("done", len(S), "storm-county rows;", len(M), "county-months", flush=True)

if __name__ == "__main__":
    main()
