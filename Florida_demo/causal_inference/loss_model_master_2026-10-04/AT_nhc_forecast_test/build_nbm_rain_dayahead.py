#!/usr/bin/env python3
"""NBM forecast rain with lead counted to the target day (policy_v3_dayahead.json, addendum_rain): for each 2021-2024 storm, lead L = 1..3 days and UTC day D of the storm window,
the county mean NBM rain of day D from the run at 12 UTC of D - L (reader and county mean of build_nbm_rain.day_rain). Output daily_rain_nbm_dayahead.csv (not committed) and build_nbm_rain_dayahead_log.json."""
import time, json
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
from build_nbm_rain import day_rain, HERE
LEAD_DAYS = [1, 2, 3]
if __name__ == "__main__":
    t0 = time.time(); N = set(pd.read_csv(HERE / "daily_wind_nbm.csv", usecols=["storm_id"]).storm_id.unique())
    D = pd.read_csv(HERE / "daily_wind.csv", usecols=["source", "storm_id", "day"]).drop_duplicates(); D["day"] = pd.to_datetime(D.day); D = D[(D.source == "hurdat") & D.storm_id.isin(N)]
    DA = pd.read_csv(HERE / "daily_wind_dayahead.csv", usecols=["variant", "lead_days", "storm_id", "day"]).drop_duplicates(); DA["day"] = pd.to_datetime(DA.day); DA = DA[(DA.variant == "primary") & DA.storm_id.isin(N)]
    plan = []
    for L in LEAD_DAYS:
        for sid in sorted(N):
            days = set(D[D.storm_id == sid].day) | set(DA[(DA.storm_id == sid) & (DA.lead_days == L)].day)
            for d in sorted(days): plan.append((L, sid, d - pd.Timedelta(days=L) + pd.Timedelta(hours=12), d))
    jobs = sorted({(T, d) for _, _, T, d in plan}); print(len(plan), "storm-lead-days,", len(jobs), "unique reads", flush=True)
    with ThreadPoolExecutor(8) as ex: res = dict(zip(jobs, ex.map(lambda j: day_rain(*j), jobs)))
    rows, log = [], {"missing": [], "fallback": [], "n_storm_lead_days": len(plan), "n_unique_reads": len(jobs)}
    for L, sid, T, d in plan:
        out, cyc, k, mx, err = res[(T, d)]
        if out is None: log["missing"].append({"lead_days": L, "storm_id": sid, "day": str(d.date()), "error": str(err)}); continue
        if k: log["fallback"].append({"lead_days": L, "storm_id": sid, "day": str(d.date()), "cycle_used": str(cyc), "steps_of_6h": int(k)})
        for cc, v in out.items(): rows.append({"lead_days": L, "storm_id": sid, "day": d.date().isoformat(), "county_code": cc, "rain_mm": v, "cycle": str(cyc), "fallback_steps": int(k), "max_lead_h": int(mx)})
    R = pd.DataFrame(rows); R.to_csv(HERE / "daily_rain_nbm_dayahead.csv", index=False); log["wall_s"] = round(time.time() - t0); json.dump(log, open(HERE / "build_nbm_rain_dayahead_log.json", "w"), indent=1)
    print(R.groupby("lead_days").agg(storms=("storm_id", "nunique"), rows=("rain_mm", "size"), nan=("rain_mm", lambda x: int(x.isna().sum()))), "missing", len(log["missing"]), "fallback", len(log["fallback"]), f"{time.time()-t0:.0f}s")
