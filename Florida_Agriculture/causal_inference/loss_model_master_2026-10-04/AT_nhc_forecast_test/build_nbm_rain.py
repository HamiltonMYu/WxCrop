#!/usr/bin/env python3
"""NBM forecast rain for the 2021-2024 storms of the NHC-forecast test (policy_rain.json). For every storm, lead and UTC day of the storm window that does not end before the advisory time T,
the county mean of the NBM daily rain as the product would show it at T: four 6-h APCP accumulations of one run (run = min(T, 00Z of the day), stepped back 6 h when a field is missing),
read with the product reader (Agents.Hazard_Layers._NbmExtra._read), reprojected with area averaging onto the 1 km county-label grid and averaged per county (Agents/County_Daily_Index rule).
Output daily_rain_nbm.csv: lead, storm_id, day, county_code, rain_mm, advisory, cycle, fallback_steps, max_lead_h (not committed). Days with no usable run are listed in build_nbm_rain_log.json."""
import sys, time, json
from pathlib import Path
from datetime import timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import numpy as np, pandas as pd, requests
from rasterio.warp import reproject
from rasterio.enums import Resampling
from Agents.Hazard_Layers import _NbmExtra
from Agents.On_Demand_Weather import WeatherDataError
from Agents.Weather_Counties import county_domain
HERE = Path(__file__).resolve().parent; LEADS = [0, 24, 48, 72, 96]; MAX_STEPS = 8
nbm = _NbmExtra(); features, labels, affine = county_domain(); codes = {i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}

def day_rain(T, day):
    """County rain (mm) of UTC day `day` from the NBM run the product would use at time T. Returns (dict county->mm or None, cycle, steps, max lead, last error)."""
    d0 = pd.Timestamp(day); cyc0 = min(pd.Timestamp(T), d0); err = None
    for k in range(MAX_STEPS + 1):
        cyc = cyc0 - pd.Timedelta(hours=6 * k); Ls = [int((d0 + pd.Timedelta(hours=h) - cyc).total_seconds() // 3600) for h in (6, 12, 18, 24)]
        if not all(6 <= L <= 240 for L in Ls): err = f"lead outside 6..240 h ({Ls})"; continue
        issue = cyc.to_pydatetime().replace(tzinfo=timezone.utc)
        try:
            vs = [nbm._read(issue, L, f":APCP:surface:{L-6}-{L} hour acc fcst:") for L in Ls]
        except (WeatherDataError, requests.RequestException) as exc:
            err = f"{cyc:%Y-%m-%d %HZ}: {exc}"; continue
        tot = np.nansum(np.stack([v[0] for v in vs]), axis=0); tr, crs = vs[0][1], vs[0][2]
        dst = np.full(labels.shape, np.nan, "float32")
        reproject(np.where(np.isfinite(tot), tot, np.nan).astype("float32"), dst, src_transform=tr, src_crs=crs, dst_transform=affine, dst_crs="EPSG:5070", resampling=Resampling.average, src_nodata=np.nan, dst_nodata=np.nan)
        out = {}
        for lid, cc in codes.items():
            x = dst[labels == lid]; x = x[np.isfinite(x)]; out[cc] = float(x.mean()) if x.size >= 10 else np.nan
        return out, cyc, k, max(Ls), err
    return None, None, None, None, err

if __name__ == "__main__":
    t0 = time.time()
    D = pd.read_csv(HERE / "daily_wind.csv", usecols=["source", "storm_id", "day", "true_lead"]).drop_duplicates(); D["day"] = pd.to_datetime(D.day)
    A = pd.read_csv(HERE / "advisory_index.csv"); A["advisory"] = pd.to_datetime(A.advisory); N = pd.read_csv(HERE / "daily_wind_nbm.csv", usecols=["storm_id"]).storm_id.unique()
    plan = []   # (lead, storm, T, day)
    for Lh in LEADS:
        a = A[(A.source == f"lead_{Lh}") & (A.true_lead == True) & A.storm_id.isin(N)]
        for sid, T in zip(a.storm_id, a.advisory):
            days = set(D[(D.source == "hurdat") & (D.storm_id == sid)].day) | set(D[(D.source == f"lead_{Lh}") & (D.storm_id == sid) & (D.true_lead == True)].day)
            for d in sorted(days):
                if d >= T.normalize(): plan.append((Lh, sid, T, d))   # a day that ends at or before T keeps observed rain
    jobs = sorted({(T, d) for _, _, T, d in plan}); print(len(plan), "storm-lead-days,", len(jobs), "unique (advisory, day) reads", flush=True)
    with ThreadPoolExecutor(8) as ex: res = dict(zip(jobs, ex.map(lambda j: day_rain(*j), jobs)))
    rows, log = [], {"missing": [], "fallback": [], "n_storm_lead_days": len(plan), "n_unique_reads": len(jobs)}
    for Lh, sid, T, d in plan:
        out, cyc, k, mx, err = res[(T, d)]
        if out is None: log["missing"].append({"lead": Lh, "storm_id": sid, "advisory": str(T), "day": str(d.date()), "error": str(err)}); continue
        if k: log["fallback"].append({"lead": Lh, "storm_id": sid, "advisory": str(T), "day": str(d.date()), "cycle_used": str(cyc), "steps_of_6h": int(k), "first_error": str(err)})
        for cc, v in out.items(): rows.append({"lead": Lh, "storm_id": sid, "day": d.date().isoformat(), "county_code": cc, "rain_mm": v, "advisory": str(T), "cycle": str(cyc), "fallback_steps": int(k), "max_lead_h": int(mx)})
    R = pd.DataFrame(rows); R.to_csv(HERE / "daily_rain_nbm.csv", index=False); log["wall_s"] = round(time.time() - t0); json.dump(log, open(HERE / "build_nbm_rain_log.json", "w"), indent=1)
    print(R.groupby("lead").agg(storms=("storm_id", "nunique"), days=("day", "nunique"), rows=("rain_mm", "size"), nan=("rain_mm", lambda x: int(x.isna().sum()))), "missing", len(log["missing"]), "fallback", len(log["fallback"]), f"{time.time()-t0:.0f}s")
