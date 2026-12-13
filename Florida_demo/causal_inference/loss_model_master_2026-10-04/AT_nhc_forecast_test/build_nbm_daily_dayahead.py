#!/usr/bin/env python3
"""Model-only forecast wind with lead counted to the target day (policy_v3_dayahead.json, addendum_nbm_wind): for each 2021-2024 storm of daily_wind_nbm.csv, lead L = 1..3 days and best-track day D,
NBM 10 m gust / 1.3 from the run at 12 UTC of D - L, maximum over the hours of day D, county p90 (reader and rule of build_nbm_daily.py). Output daily_wind_nbm_dayahead.csv (not committed)."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
import numpy as np, pandas as pd
from build_nbm_daily import leads_for_day, gust, lab, codes, HERE
LEAD_DAYS = [1, 2, 3]

def one(job):
    sid, L, day = job; issue = (day - pd.Timedelta(days=L) + pd.Timedelta(hours=12)).to_pydatetime().replace(tzinfo=timezone.utc)
    fields = [g for h in leads_for_day(issue, day.to_pydatetime()) if (g := gust(issue, h)) is not None]
    if not fields: return []
    cm = np.nanmax(np.stack(fields), axis=0)
    return [{"lead_days": L, "storm_id": sid, "day": day, "county_code": codes[lid], "w_p90": float(np.nanquantile(cm[lab == lid], 0.9)), "day_max_ms": float(np.nanmax(cm)), "issue": issue.isoformat(), "n_hours": len(fields)} for lid in np.unique(lab)]

if __name__ == "__main__":
    t0 = time.time(); N = sorted(pd.read_csv(HERE / "daily_wind_nbm.csv", usecols=["storm_id"]).storm_id.unique())
    D = pd.read_csv(HERE / "daily_wind.csv", usecols=["source", "storm_id", "day"]).drop_duplicates(); D["day"] = pd.to_datetime(D.day); D = D[(D.source == "hurdat") & D.storm_id.isin(N)]
    jobs = [(sid, L, pd.Timestamp(d)) for L in LEAD_DAYS for sid in N for d in sorted(D[D.storm_id == sid].day.unique())]; print(len(N), "storms", len(jobs), "storm-lead-days", flush=True)
    with ThreadPoolExecutor(12) as ex: res = list(ex.map(one, jobs))
    R = pd.DataFrame([r for rs in res for r in rs]); R.to_csv(HERE / "daily_wind_nbm_dayahead.csv", index=False)
    print(R.groupby("lead_days").agg(storms=("storm_id", "nunique"), days=("day", "nunique"), min_hours=("n_hours", "min")), "empty jobs", sum(1 for r in res if not r), f"{time.time()-t0:.0f}s")
