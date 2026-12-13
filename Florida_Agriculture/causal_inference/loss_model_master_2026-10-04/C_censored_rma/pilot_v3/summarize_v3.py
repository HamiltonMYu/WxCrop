#!/usr/bin/env python3
"""Recompute v3 summary from saved predictions (fit_v3 crashed in qcut on the NaN variant D)."""
import json, sys, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); import fit_v3 as f3
M = pd.read_csv(HERE / "fold_metrics_v3.csv"); P = pd.read_csv(HERE / "predictions_v3.csv.gz", low_memory=False)
models = [m for m in list(f3.RUNS) + ["tweedie_v3"] if P[f"lc_{m}"].notna().all()]
nan_models = {m: int(P[f"lc_{m}"].isna().sum()) for m in list(f3.RUNS) if P[f"lc_{m}"].isna().any()}
A = M[M.subset == "all"]; z = A[A.model == "zero"].set_index("year").wRMSE_lc; tw = A[A.model == "tweedie_v3"].set_index("year").wRMSE_lc
def ratio(model, sub="all", yrs=None):
    s = M[(M.model == model) & (M.subset == sub)]; s = s if yrs is None else s[s.year.isin(yrs)]; return float(s.pred_usd.sum() / s.obs_usd.sum())
cal = []
for mname in models:
    lc = P[f"lc_{mname}"].values; L = P.liability.values; obs = P.LC.values; q = pd.qcut(pd.Series(lc).rank(method="first"), 10, labels=False).values
    for b in range(10):
        m = q == b; cal.append({"model": mname, "decile": b + 1, "pred_usd": float((lc[m] * L[m]).sum()), "obs_usd": float((obs[m] * L[m]).sum())})
cal = pd.DataFrame(cal); cal.to_csv(HERE / "calibration_v3.csv", index=False)
summ = {"nan_variants_excluded": nan_models, "models": {}}
for mname in models:
    r = A[A.model == mname].set_index("year").wRMSE_lc; top = cal[(cal.model == mname) & (cal.decile == 10)].iloc[0]
    summ["models"][mname] = {"pooled_ratio": ratio(mname), "storm_month_ratio": ratio(mname, "storm_months"), "ratio_2017": ratio(mname, yrs=[2017]), "ratio_2022": ratio(mname, yrs=[2022]), "ratio_2024": ratio(mname, yrs=[2024]),
                             "years_beat_zero_wRMSE": int((r < z).sum()), "years_beat_tweedie_wRMSE": int((r < tw).sum()), "top_decile_pred_over_obs": float(top.pred_usd / top.obs_usd),
                             "median_storm_month_spearman": float(M[(M.model == mname) & (M.subset == "storm_months")].spearman_cm.median())}
for key in ["ABC", "A"]:
    f = summ["models"][key]
    summ[f"pass_checks_{key}"] = {"pooled_ratio_in_0.67_1.5": 0.67 <= f["pooled_ratio"] <= 1.5, "ratio_2022_and_2024_ge_0.67": f["ratio_2022"] >= 0.67 and f["ratio_2024"] >= 0.67,
        "wRMSE_beats_zero_ge_14_and_tweedie_ge_11": f["years_beat_zero_wRMSE"] >= 14 and f["years_beat_tweedie_wRMSE"] >= 11, "top_decile_in_0.7_1.4": 0.7 <= f["top_decile_pred_over_obs"] <= 1.4}
    summ[f"passed_all_{key}"] = all(summ[f"pass_checks_{key}"].values())
# full-sample params for A and ABC
uni = pd.read_csv(HERE / "universe_v3.csv.gz", low_memory=False, dtype={"county_code": str})
wx = pd.read_csv(f3.v1.R / "monthly_weather.csv"); dose = pd.read_csv(HERE.parent / "pilot_v2/county_month_wind_dose.csv")
clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in ["w_max", "r_max", "h_max", "d_hours", "r_sum", "r_sum_lag1"]}; clim["w_era_nontc"] = clim["w_max"]
for col in ["w_h_p90", "w_h_agw"]: zc = dose[col].dropna().values; clim[col] = {"p50": float(np.quantile(zc, .5)), "p95": float(np.quantile(zc, .95)), "p99": float(np.quantile(zc, .99))}
summ["full_fit_params"] = {n: f3.Model3(c["haz"], clim, c["lam"], c["useR"]).fit(uni).params() for n, c in f3.RUNS.items() if n in ("A", "ABC")}
json.dump(summ, open(HERE / "summary_v3.json", "w"), indent=2, default=float)
print(pd.DataFrame(summ["models"]).T.round(3).to_string()); print("NaN variants excluded:", nan_models)
for k in ["A", "ABC"]: print(k, json.dumps(summ[f"pass_checks_{k}"]), summ[f"passed_all_{k}"])
for k in ["A", "ABC"]:
    p = summ["full_fit_params"][k]; print(k, "beta_logR_citrus", round(p["beta_logR_citrus"], 3), "sigma", p["sigma"], "\n  citrus", p["theta_by_group"]["citrus"], "\n  vegetable", p["theta_by_group"]["vegetable"], "\n  tau", p["tau"])
