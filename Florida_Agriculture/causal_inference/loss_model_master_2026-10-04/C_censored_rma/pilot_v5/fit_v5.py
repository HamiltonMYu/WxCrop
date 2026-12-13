#!/usr/bin/env python3
import json, math, sys, time, numpy as np, pandas as pd, torch
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / "pilot_v4")); sys.path.insert(0, str(HERE.parent / "pilot_v3")); sys.path.insert(0, str(HERE.parent / "pilot"))
import fit_v4 as f4; f3 = f4.f3; v1 = f3.v1
torch.set_default_dtype(torch.float64)
uni = pd.read_csv(HERE.parent / "pilot_v3/universe_v3.csv.gz", low_memory=False, dtype={"county_code": str})
pw = pd.read_csv(HERE.parent / "pilot_v4/phenology_weights.csv").rename(columns={"p": "pheno_w"}); uni = uni.merge(pw, on=["group", "month"], how="left")
sd = pd.read_csv(HERE / "phenology_stormday_weights.csv", dtype={"county_code": str}); uni = uni.merge(sd, on=["county_code", "loss_ym", "group"], how="left")
uni["pheno_w_month"] = uni.pheno_w; uni["pheno_w_day"] = uni.pheno_w_day.fillna(uni.pheno_w)
wx = pd.read_csv(v1.R / "monthly_weather.csv"); dose = pd.read_csv(HERE.parent / "pilot_v2/county_month_wind_dose.csv")
clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in ["w_max", "r_max", "h_max", "d_hours", "r_sum", "r_sum_lag1"]}; clim["w_era_nontc"] = clim["w_max"]
z = dose.w_h_p90.dropna().values; clim["w_h_p90"] = {"p50": float(np.quantile(z, .5)), "p95": float(np.quantile(z, .95)), "p99": float(np.quantile(z, .99))}
RUNS = {"E2": "pheno_w_month", "E2_day": "pheno_w_day"}; t0 = time.time(); rows = []; preds = []
for yr in sorted(uni.year.unique()):
    tr, te = uni[uni.year != yr], uni[uni.year == yr].copy(); L = te.liability.values
    for name, col in RUNS.items():
        trc = tr.assign(pheno_w=tr[col]); tec = te.assign(pheno_w=te[col]); p = f4.Model4(f4.HAZ, clim, 0.1, True, "learned").fit(trc).predict(tec); te[f"lc_{name}"] = p
        rows.append({"year": yr, "model": name, "obs_usd": float(te.I_weather.sum()), "pred_usd": float((p * L).sum()), "wRMSE": f3.wrmse(te.LC.values, p, L), "wRMSE_zero": f3.wrmse(te.LC.values, np.zeros(len(te)), L)})
    preds.append(te); print(f"year {yr}: obs ${te.I_weather.sum()/1e6:.1f}M " + " ".join(f"{n} ${(te[f'lc_{n}']*L).sum()/1e6:.1f}M" for n in RUNS) + f" [{time.time()-t0:.0f}s]", flush=True)
Fm = pd.DataFrame(rows); P = pd.concat(preds); Fm.to_csv(HERE / "fold_metrics_v5.csv", index=False); P.to_csv(HERE / "predictions_v5.csv.gz", index=False, compression="gzip")
tw = pd.read_csv(HERE.parent / "pilot_v3/fold_metrics_v3.csv"); tw = tw[(tw.subset == "all") & (tw.model == "tweedie_v3")].set_index("year").wRMSE_lc
summ = {"models": {}, "vegetable_months": {}}
for name in RUNS:
    s = Fm[Fm.model == name]; r = lambda yrs: float(s[s.year.isin(yrs)].pred_usd.sum() / s[s.year.isin(yrs)].obs_usd.sum())
    sm = P[P.storm_month.astype(bool)]; g = sm.assign(pred=sm[f"lc_{name}"] * sm.liability).groupby(["county_code", "loss_ym"]).agg(o=("I_weather", "sum"), p=("pred", "sum"))
    lc = P[f"lc_{name}"].values; Lp = P.liability.values; q = pd.qcut(pd.Series(lc).rank(method="first"), 10, labels=False).values; top = q == 9
    summ["models"][name] = {"pooled_ratio": float(s.pred_usd.sum() / s.obs_usd.sum()), "ratio_2017": r([2017]), "ratio_2022": r([2022]), "ratio_2024": r([2024]), "years_beat_zero_wRMSE": int((s.wRMSE < s.wRMSE_zero).sum()), "years_beat_tweedie_wRMSE": int((s.set_index("year").wRMSE < tw).sum()),
                            "top_decile_pred_over_obs": float((lc[top] * Lp[top]).sum() / (P.LC.values[top] * Lp[top]).sum()), "storm_month_spearman_pooled": float(spearmanr(g.o, g.p).correlation)}
    for ym in ["2017-09", "2022-09", "2024-10"]:
        d = P[(P.loss_ym == ym) & (P.group == "vegetable")]; summ["vegetable_months"][f"{name}_{ym}"] = {"obs_M": round(d.I_weather.sum() / 1e6, 1), "pred_M": round((d[f"lc_{name}"] * d.liability).sum() / 1e6, 1), "pheno_w_used": float(d[RUNS[name]].iloc[0]) if len(d) else None}
for name in RUNS:
    f = summ["models"][name]; summ[f"pass_{name}"] = all([0.67 <= f["pooled_ratio"] <= 1.5, f["ratio_2022"] >= 0.67 and f["ratio_2024"] >= 0.67, f["years_beat_zero_wRMSE"] >= 14 and f["years_beat_tweedie_wRMSE"] >= 11, 0.7 <= f["top_decile_pred_over_obs"] <= 1.4])
full = f4.Model4(f4.HAZ, clim, 0.1, True, "learned").fit(uni.assign(pheno_w=uni.pheno_w_day)); summ["full_fit_E2_day"] = full.params(); summ["runtime_s"] = round(time.time() - t0, 1)
json.dump(summ, open(HERE / "summary_v5.json", "w"), indent=2, default=float); print(json.dumps({k: summ[k] for k in summ if k != "full_fit_E2_day"}, indent=1, default=float)); print("eta", summ["full_fit_E2_day"]["eta"])
