#!/usr/bin/env python3
"""Periphery fix: add tropical-storm-force extent (share of county land >= 18 m/s) to U1+H1; LOYO 2004-2024; permutation null (2 seeds, within-county shuffle)."""
import json, sys, time, numpy as np, pandas as pd, torch
from pathlib import Path
from scipy.stats import spearmanr
M = Path("/path/to/WxCrop/Florida_Agriculture/causal_inference/loss_model_master_2026-10-04"); sys.path.insert(0, str(M / "U_zero_inflated")); import fit_zero_inflated as Z
src = (M / "Y_tail_fix/fit_tail.py").read_text().split("VARIANTS = ")[0]; ns = {"__name__": "x", "__file__": str(M / "Y_tail_fix/fit_tail.py")}; exec(src, ns)
uni, clim, BASE, TailModel, f3 = ns["uni"], ns["clim"], ns["BASE"], ns["TailModel"], ns["f3"]
ext = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}).groupby(["county_code", "loss_ym"]).frac_cells_ge_18ms.max().reset_index()
uni = uni.merge(ext, on=["county_code", "loss_ym"], how="left"); uni["frac_cells_ge_18ms"] = uni.frac_cells_ge_18ms.fillna(0.0); clim["frac_cells_ge_18ms"] = {"p50": 0.0, "p95": 0.5, "p99": 1.0}
H1 = BASE + ["frac_cells_ge_33ms", "w_h_max"]; H5 = H1 + ["frac_cells_ge_18ms"]
years = sorted(uni.year.unique()); L = uni.liability.values; obs = uni.LC.values; sm = uni.storm_month.values.astype(bool); t0 = time.time()
def loyo(df, haz):
    col = np.zeros(len(df))
    for yr in years:
        tr, te = df.year != yr, df.year == yr; col[te.values] = Z.fit_safe(TailModel(haz, clim, False, False), df[tr]).predict(df[te])
    return col
def metrics(df, p):
    pred = p * L; cm = df[sm].assign(pr=pred[sm]).groupby(["county_code", "loss_ym"]).agg(o=("I_weather", "sum"), pr=("pr", "sum")); big = cm[cm.o >= 1e6]; r = big.pr / big.o
    d = df.assign(pred=pred); band = d[(d.w_h_p90 > 20) & (d.w_h_p90 <= 25)]; yb = sum(f3.wrmse(obs[(df.year == y).values], p[(df.year == y).values], L[(df.year == y).values]) < f3.wrmse(obs[(df.year == y).values], np.zeros(((df.year == y).values).sum()), L[(df.year == y).values]) for y in years)
    ev = {k: float(pred[(df.loss_ym == ym).values].sum() / df.I_weather.values[(df.loss_ym == ym).values].sum()) for k, ym in [("Charley", "2004-08"), ("Irma", "2017-09"), ("Michael", "2018-10"), ("Ian", "2022-09"), ("Milton", "2024-10")]}
    return {"pooled_ratio": float(pred.sum() / df.I_weather.sum()), "wRMSE": f3.wrmse(obs, p, L), "years_beat_zero": int(yb), "storm_spearman": float(spearmanr(cm.o, cm.pr).correlation), "big_within_2x": float(((r >= 0.5) & (r <= 2)).mean()), "big_under_3x": int((r < 1/3).sum()), "band20_25_ratio": float(band.pred.sum() / band.I_weather.sum()), **{f"ev_{k}": v for k, v in ev.items()}}
res = {}
P = uni.copy()
for name, haz in [("H1", H1), ("H5_ts_extent", H5)]:
    col = loyo(uni, haz); P[f"lc_{name}"] = col; res[name] = metrics(uni, col); print(name, {k: round(v, 3) if isinstance(v, float) else v for k, v in res[name].items()}, f"[{time.time()-t0:.0f}s]", flush=True)
for seed in (1, 2):
    rng = np.random.default_rng(seed); d2 = uni.copy()
    for cc, idx in d2.groupby("county_code").indices.items(): d2.loc[d2.index[idx], "frac_cells_ge_18ms"] = rng.permutation(d2.loc[d2.index[idx], "frac_cells_ge_18ms"].values)
    res[f"perm_seed{seed}"] = metrics(d2, loyo(d2, H5)); print("perm", seed, {k: round(v, 3) if isinstance(v, float) else v for k, v in res[f"perm_seed{seed}"].items()}, flush=True)
full = Z.fit_safe(TailModel(H5, clim, False, False), uni).params(); res["H5_full_fit_theta_ts_extent"] = {g: full["theta_by_group"][g]["frac_cells_ge_18ms"] for g in full["theta_by_group"]}
P.to_csv(M / "Y_tail_fix/predictions_periphery.csv.gz", index=False, compression="gzip"); json.dump(res, open(M / "Y_tail_fix/periphery_summary.json", "w"), indent=2, default=float); print("DONE")
