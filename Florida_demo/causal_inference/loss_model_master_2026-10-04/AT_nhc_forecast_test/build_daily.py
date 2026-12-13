#!/usr/bin/env python3
"""Daily (UTC) county p90 sustained wind from NHC OFCL forecasts and from HURDAT best track, same wind field code. Lead anchor = onset of >=18 m/s winds in Florida (HURDAT).
Output daily_wind.csv: source, storm_id, day, county_code, w_p90, day_max_ms (max over all Florida cells that day), advisory, true_lead."""
import sys, time
sys.argv = [sys.argv[0], "onset"]
from build_ofcl_wind import *            # noqa
import build_ofcl_wind as B

def daily_fields(pts):
    lon, lat = B.G["lon"], B.G["lat"]; bl, bt = B.G["bbox_lon"], B.G["bbox_lat"]; days = {}
    for pt in interp_hourly(pts):
        if not ((bl[0] - 10 <= pt.lon <= bl[1] + 10) and (bt[0] - 10 <= pt.lat <= bt[1] + 10)): continue
        d = haversine(pt.lon, pt.lat, lon, lat); m = d <= NEAR_KM
        if not m.any(): continue
        v = wind_profile(d[m], bearing_quadrant(pt.lon, pt.lat, lon[m], lat[m]), pt)
        k = pt.t.normalize(); a = days.setdefault(k, np.zeros(len(lon))); a[m] = np.maximum(a[m], v)
    return days

def job(args):
    sid, = args
    if not B.G: B.init()
    t_on = B.onset_time(sid); adv = parse_adeck(sid); out = []
    key = next(k for k in B._HD if k[0] == sid); hpts = [p for p in B._HD[key] if not np.isnan(p.vmax)]
    plan = [("hurdat", hpts, None)] + [(src,) + tuple(track_for(adv, src, t_on)) for src in ["analysis"] + [f"lead_{L}" for L in LEADS]]
    for src, pts, meta in plan:
        if not pts: continue
        for day, cm in daily_fields(pts).items():
            w = cm * KT
            if w.max() < 10: continue
            for lid in np.unique(B.G["lab"]):
                mm = B.G["lab"] == lid
                out.append({"source": src, "storm_id": sid, "day": day, "county_code": B.G["codes"][lid], "w_p90": float(np.quantile(w[mm], 0.9)), "day_max_ms": float(w.max()), "advisory": (meta[0] if meta else None), "true_lead": (meta[1] if meta else None)})
    return out

if __name__ == "__main__":
    t0 = time.time(); S = pd.read_csv(PV2 / "storm_county_wind_dose.csv", dtype={"county_code": str}); ids = sorted(S.storm_id.unique())
    with Pool(12) as p: res = p.map(job, [(s,) for s in ids], chunksize=1)
    D = pd.DataFrame([r for rs in res for r in rs]); D.to_csv(HERE / "daily_wind.csv", index=False); print(D.groupby("source").storm_id.nunique(), len(D), f"{time.time()-t0:.0f}s")
