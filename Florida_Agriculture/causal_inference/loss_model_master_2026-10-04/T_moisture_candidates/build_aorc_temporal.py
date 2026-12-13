#!/usr/bin/env python3
"""Candidate 1: temporal structure of rain from the audited daily county AORC means: 7/14/30-day accumulations, wet-day counts, consecutive wet days."""
import numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
D = pd.read_csv("/path/to/WxCrop/research/ipwt_daily/monthly_county_grade_2026_10_01/daily_county_wr.csv.gz", dtype={"county_code": str})
print(D.columns.tolist(), len(D), D.date.min(), D.date.max())
rcol = [c for c in D.columns if c.startswith("r")][0]
D["date"] = pd.to_datetime(D.date); D = D.sort_values(["county_code", "date"])
rows = []
for cc, g in D.groupby("county_code"):
    s = g.set_index("date")[rcol].asfreq("D")
    r7 = s.rolling(7, min_periods=7).sum(); r14 = s.rolling(14, min_periods=14).sum(); r30 = s.rolling(30, min_periods=30).sum()
    wet = (s >= 10).astype(float); run = wet.groupby((wet == 0).cumsum()).cumsum()   # consecutive wet-day run length
    wet2 = (s >= 2).astype(float); run2 = wet2.groupby((wet2 == 0).cumsum()).cumsum()
    f = pd.DataFrame({"r7_max": r7, "r14_max": r14, "r30_max": r30, "wet10_run_max": run, "wet2_run_max": run2, "wet10_days": wet, "rain": s})
    m = f.resample("MS").agg({"r7_max": "max", "r14_max": "max", "r30_max": "max", "wet10_run_max": "max", "wet2_run_max": "max", "wet10_days": "sum", "rain": ["sum", "count"]})
    m.columns = ["r7_max", "r14_max", "r30_max", "wet10_run_max", "wet2_run_max", "wet10_days", "r_sum_chk", "n_days"]; m["county_code"] = cc; m["loss_ym"] = m.index.strftime("%Y-%m"); rows.append(m.reset_index(drop=True))
M = pd.concat(rows); M = M[M.n_days >= 26].drop(columns="n_days"); M.to_csv(HERE / "county_month_aorc_temporal.csv", index=False)
print(len(M), "county-months"); print(M[["r7_max", "r14_max", "r30_max", "wet10_run_max", "wet2_run_max", "wet10_days"]].describe().round(1).T.to_string())
