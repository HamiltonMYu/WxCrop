#!/usr/bin/env python3
"""County sustained-wind dose from NHC official forecasts (ATCF a-deck OFCL) at several lead times, same wind-field code as build_hurdat_wind_dose.py.
Outputs storm_county_wind_{source}.csv with the same columns as the HURDAT file (closest_time = that source's own closest approach)."""
from __future__ import annotations
import sys, gzip, math, time
from pathlib import Path
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; PV2 = HERE.parent / "C_censored_rma" / "pilot_v2"
sys.path.insert(0, str(PV2)); sys.path.insert(0, "/path/to/WxCrop")
from build_hurdat_wind_dose import Pt, interp_hourly, haversine, bearing_quadrant, wind_profile, KT, NEAR_KM, parse_hurdat, HURDAT
from Agents.Weather_Counties import county_domain
from pyproj import Transformer
LEADS = [0, 24, 48, 72, 96, 120]
ANCHOR = sys.argv[1] if len(sys.argv) > 1 else "closest"

def parse_adeck(sid):
    f = HERE / "adeck" / f"a{sid[:2].lower()}{sid[2:4]}{sid[4:]}.dat.gz"; adv = {}
    for line in gzip.open(f, "rt", errors="ignore"):
        p = [x.strip() for x in line.split(",")]
        if len(p) < 20 or p[4] != "OFCL": continue
        try: tau = int(p[5]); dtg = pd.Timestamp(f"{p[2][:4]}-{p[2][4:6]}-{p[2][6:8]} {p[2][8:10]}:00")
        except ValueError: continue
        if tau > 120: continue
        def ll(s, neg): v = float(s[:-1]) / 10; return -v if s[-1] in neg else v
        try: lat = ll(p[6], "S"); lon = ll(p[7], "W"); vmax = float(p[8])
        except ValueError: continue
        d = adv.setdefault(dtg, {}).setdefault(tau, {"lat": lat, "lon": lon, "vmax": vmax if vmax > 0 else np.nan, "radii": {34: [np.nan] * 4, 50: [np.nan] * 4, 64: [np.nan] * 4}, "rmw": np.nan})
        try: rad = int(p[11])
        except ValueError: rad = 0
        if rad in (34, 50, 64):
            for q in range(4):
                try: v = float(p[13 + q]); d["radii"][rad][q] = v if v > 0 else np.nan
                except ValueError: pass
        try: r = float(p[19]); d["rmw"] = r if r > 0 else d["rmw"]
        except (ValueError, IndexError): pass
    return adv

def to_pts(dtg, taus):
    return [Pt(dtg + pd.Timedelta(hours=t), d["lat"], d["lon"], d["vmax"], d["radii"], d["rmw"]) for t, d in sorted(taus.items()) if not np.isnan(d["vmax"])]

def track_for(adv, source, t_close):
    """Return list of Pt for the requested source or None."""
    if source == "analysis":
        pts = {}
        for dtg, taus in sorted(adv.items()):
            if 0 in taus: pts[dtg] = taus[0]
        L = [Pt(d, v["lat"], v["lon"], v["vmax"], v["radii"], v["rmw"]) for d, v in sorted(pts.items()) if not np.isnan(v["vmax"])]
        return L if len(L) >= 2 else None, None
    L = int(source.split("_")[1]); cands = [d for d in sorted(adv) if d <= t_close - pd.Timedelta(hours=L) and 0 in adv[d] and len(adv[d]) >= 2]
    true_lead = bool(cands)
    dtg = cands[-1] if cands else next((d for d in sorted(adv) if 0 in adv[d] and len(adv[d]) >= 2), None)
    if dtg is None: return None, None
    pts = to_pts(dtg, adv[dtg]); return (pts if len(pts) >= 2 else None), (dtg, true_lead)

G = {}
def init():
    features, labels, affine = county_domain(); rows, cols = np.nonzero(labels)
    x = affine.c + (cols + 0.5) * affine.a; y = affine.f + (rows + 0.5) * affine.e
    lon, lat = Transformer.from_crs(5070, 4326, always_xy=True).transform(x, y)
    G.update(lon=lon, lat=lat, lab=labels[rows, cols], codes={i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}, names={i + 1: f["properties"].get("NAME", "") for i, f in enumerate(features)}, bbox_lon=(lon.min(), lon.max()), bbox_lat=(lat.min(), lat.max()))

def field(pts):
    lon, lat, lab = G["lon"], G["lat"], G["lab"]; bl, bt = G["bbox_lon"], G["bbox_lat"]; hourly = interp_hourly(pts); cellmax = np.zeros(len(lon)); closest_t = None; closest_d = np.inf
    for pt in hourly:
        if not ((bl[0] - 10 <= pt.lon <= bl[1] + 10) and (bt[0] - 10 <= pt.lat <= bt[1] + 10)): continue
        dc = haversine(pt.lon, pt.lat, np.array([np.mean(bl)]), np.array([np.mean(bt)]))[0]
        if dc > NEAR_KM + 400: continue
        d = haversine(pt.lon, pt.lat, lon, lat); m = d <= NEAR_KM
        if not m.any(): continue
        q = bearing_quadrant(pt.lon, pt.lat, lon[m], lat[m]); v = wind_profile(d[m], q, pt); cellmax[m] = np.maximum(cellmax[m], v)
        if d.mean() < closest_d: closest_d, closest_t = d.mean(), pt.t
    return cellmax, closest_t

_HD = {}
def onset_time(sid):
    """First hour at which the HURDAT best-track field puts >=18 m/s on any Florida cell (>=10 m/s if the storm never reaches 18)."""
    if not _HD: _HD.update(parse_hurdat(HURDAT))
    key = next(k for k in _HD if k[0] == sid); pts = [p for p in _HD[key] if not np.isnan(p.vmax)]; hourly = interp_hourly(pts); lon, lat = G["lon"], G["lat"]; first = {18: None, 10: None}
    for pt in hourly:
        bl, bt = G["bbox_lon"], G["bbox_lat"]
        if not ((bl[0] - 10 <= pt.lon <= bl[1] + 10) and (bt[0] - 10 <= pt.lat <= bt[1] + 10)): continue
        d = haversine(pt.lon, pt.lat, lon, lat); m = d <= NEAR_KM
        if not m.any(): continue
        v = wind_profile(d[m], bearing_quadrant(pt.lon, pt.lat, lon[m], lat[m]), pt).max() * KT
        for th in (18, 10):
            if first[th] is None and v >= th: first[th] = pt.t
    return first[18] or first[10]

def one(args):
    sid, t_close, sources = args
    if not G: init()
    if ANCHOR == "onset": t_close = onset_time(sid) or pd.Timestamp(t_close)
    adv = parse_adeck(sid); out = []
    for src in sources:
        pts, meta = track_for(adv, src, pd.Timestamp(t_close))
        if not pts: continue
        cellmax, ct = field(pts)
        if ct is None or cellmax.max() * KT < 10: continue
        for lid in np.unique(G["lab"]):
            m = G["lab"] == lid; w = cellmax[m] * KT
            out.append({"source": src, "storm_id": sid, "county_code": G["codes"][lid], "closest_time": ct, "w_h_p90": float(np.quantile(w, 0.9)), "w_h_mean": float(w.mean()), "w_h_max": float(w.max()),
                        "advisory": (meta[0] if meta else None), "true_lead": (meta[1] if meta else None)})
    return out

if __name__ == "__main__":
    t0 = time.time(); S = pd.read_csv(PV2 / "storm_county_wind_dose.csv", dtype={"county_code": str}); tc = S.groupby("storm_id").closest_time.first().to_dict()
    sources = ["analysis"] + [f"lead_{L}" for L in LEADS]
    jobs = [(sid, t, sources) for sid, t in tc.items()]
    with Pool(8) as p: res = p.map(one, jobs, chunksize=1)
    D = pd.DataFrame([r for rs in res for r in rs]); D.to_csv(HERE / ("storm_county_wind_ofcl.csv" if ANCHOR == "closest" else f"storm_county_wind_ofcl_{ANCHOR}.csv"), index=False)
    print(D.groupby("source").storm_id.nunique(), f"{time.time()-t0:.0f}s")
