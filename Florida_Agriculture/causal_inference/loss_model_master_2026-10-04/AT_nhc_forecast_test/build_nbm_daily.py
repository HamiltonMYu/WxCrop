#!/usr/bin/env python3
"""Model-only forecast baseline for 2021-2024 storms: NOAA NBM 10 m gust / 1.3 (the deployed non-storm rule), county p90 per UTC day, from the NBM run issued >= L h before the onset of >=18 m/s winds in Florida (same anchor/runs-on-6h-grid as OFCL leads).
Output daily_wind_nbm.csv: lead, storm_id, day, county_code, w_p90, day_max_ms, issue."""
import sys, time
sys.argv = [sys.argv[0], "onset"]
from concurrent.futures import ThreadPoolExecutor
import build_ofcl_wind as B
import numpy as np, pandas as pd
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "/path/to/WxCrop")
from Agents.Hazard_Layers import _NbmExtra
from Agents.On_Demand_Weather import WeatherDataError
from Agents.Weather_Counties import county_domain
from rasterio.warp import reproject
from rasterio.enums import Resampling
HERE = B.HERE; nbm = _NbmExtra(); B.init(); features, labels, affine = county_domain(); rows, cols = np.nonzero(labels); lab = labels[rows, cols]; codes = {i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}

def leads_for_day(issue, day):
    out = []
    for h in range(24):
        v = datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(hours=h); L = int((v - issue).total_seconds() // 3600)
        if L < 1 or L > 240: continue
        if L <= 36 or (L <= 192 and L % 3 == 0) or (L % 6 == 0): out.append(L)
    return out

def gust(issue, L):
    try: v, tr, crs = nbm._read(issue, L, f":GUST:10 m above ground:{L} hour fcst:")
    except (WeatherDataError, Exception): return None
    dst = np.full(labels.shape, np.nan, "float32")
    reproject(np.where(np.isfinite(v), v, np.nan).astype("float32"), dst, src_transform=tr, src_crs=crs, dst_transform=affine, dst_crs="EPSG:5070", resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    return dst[rows, cols] / 1.3

def one(job):
    sid, Lh, t_on, days = job; issue = pd.Timestamp(t_on) - pd.Timedelta(hours=Lh); issue = issue.floor("h"); issue = issue - pd.Timedelta(hours=issue.hour % 6); issue = issue.to_pydatetime().replace(tzinfo=timezone.utc)
    out = []
    for day in days:
        fields = [g for L in leads_for_day(issue, day.to_pydatetime()) if (g := gust(issue, L)) is not None]
        if not fields: continue
        cm = np.nanmax(np.stack(fields), axis=0)
        for lid in np.unique(lab):
            m = lab == lid; out.append({"lead": Lh, "storm_id": sid, "day": day, "county_code": codes[lid], "w_p90": float(np.nanquantile(cm[m], 0.9)), "day_max_ms": float(np.nanmax(cm)), "issue": issue.isoformat()})
    return out

if __name__ == "__main__":
    t0 = time.time(); S = pd.read_csv(B.PV2 / "storm_county_wind_dose.csv", dtype={"county_code": str}); D = pd.read_csv(HERE / "daily_wind.csv", dtype={"county_code": str}); D["day"] = pd.to_datetime(D.day)
    ids = sorted(S[(pd.to_datetime(S.closest_time) >= "2021-05-01") & (S.w_h_p90 >= 15)].storm_id.unique()); jobs = []
    for sid in ids:
        t_on = B.onset_time(sid); days = sorted(D[(D.source == "hurdat") & (D.storm_id == sid)].day.unique()); days = [pd.Timestamp(d) for d in days]
        for Lh in B.LEADS: jobs.append((sid, Lh, t_on, days))
    print(len(ids), "storms", len(jobs), "jobs", flush=True)
    with ThreadPoolExecutor(12) as ex: res = list(ex.map(one, jobs))
    R = pd.DataFrame([r for rs in res for r in rs]); R.to_csv(HERE / "daily_wind_nbm.csv", index=False); print(R.groupby("lead").storm_id.nunique(), len(R), f"{time.time()-t0:.0f}s")
