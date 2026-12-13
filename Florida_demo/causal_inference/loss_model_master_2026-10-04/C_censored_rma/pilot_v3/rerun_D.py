#!/usr/bin/env python3
"""Variant D (ag-weighted dose) alone; fixes the NaN climatology (Monroe has no FSAID cells)."""
import json, sys, time, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); import fit_v3 as f3
uni = pd.read_csv(HERE / "universe_v3.csv.gz", low_memory=False, dtype={"county_code": str})
wx = pd.read_csv(f3.v1.R / "monthly_weather.csv"); dose = pd.read_csv(HERE.parent / "pilot_v2/county_month_wind_dose.csv")
clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in ["w_max", "r_max", "h_max", "d_hours"]}; clim["w_era_nontc"] = clim["w_max"]
zc = dose.w_h_agw.dropna().values; clim["w_h_agw"] = {"p50": float(np.quantile(zc, .5)), "p95": float(np.quantile(zc, .95)), "p99": float(np.quantile(zc, .99))}
cfg = f3.RUNS["D"]; rows = []; t0 = time.time()
for yr in sorted(uni.year.unique()):
    tr, te = uni[uni.year != yr], uni[uni.year == yr]; p = f3.Model3(cfg["haz"], clim, cfg["lam"], cfg["useR"]).fit(tr).predict(te); L = te.liability.values
    rows.append({"year": yr, "obs_usd": float(te.I_weather.sum()), "pred_usd": float((p * L).sum()), "wRMSE_lc": f3.wrmse(te.LC.values, p, L)}); print(yr, round(rows[-1]["pred_usd"]/1e6,1), f"[{time.time()-t0:.0f}s]", flush=True)
R = pd.DataFrame(rows); R.to_csv(HERE / "fold_metrics_D.csv", index=False)
M = pd.read_csv(HERE / "fold_metrics_v3.csv"); z = M[(M.subset=="all")&(M.model=="zero")].set_index("year").wRMSE_lc
out = {"pooled_ratio": float(R.pred_usd.sum()/R.obs_usd.sum()), "ratio_2017": float(R[R.year==2017].pred_usd.sum()/R[R.year==2017].obs_usd.sum()), "ratio_2022": float(R[R.year==2022].pred_usd.sum()/R[R.year==2022].obs_usd.sum()), "ratio_2024": float(R[R.year==2024].pred_usd.sum()/R[R.year==2024].obs_usd.sum()), "years_beat_zero_wRMSE": int((R.set_index("year").wRMSE_lc < z).sum())}
json.dump(out, open(HERE / "summary_D.json", "w"), indent=2); print(out)
