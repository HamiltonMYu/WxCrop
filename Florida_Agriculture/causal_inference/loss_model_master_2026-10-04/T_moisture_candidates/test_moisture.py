#!/usr/bin/env python3
import glob, json, sys, time, numpy as np, pandas as pd, torch
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
sys.path.insert(0, str(M / "C_censored_rma/pilot_v4")); sys.path.insert(0, str(M / "C_censored_rma/pilot_v3")); sys.path.insert(0, str(M / "C_censored_rma/pilot")); sys.path.insert(0, "/path/to/WxCrop")
import fit_v4 as f4; f3 = f4.f3; v1 = f3.v1; torch.set_default_dtype(torch.float64)
from Agents.Weather_Counties import county_domain
features, _, _ = county_domain(); idx2code = {i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}
A = pd.read_csv(HERE / "county_month_aorc_temporal.csv", dtype={"county_code": str})
files = sorted(glob.glob(str(HERE / "soilm_daily/*.csv.gz"))); have_sm = len(files) > 0
if have_sm:
    Sd = pd.concat([pd.read_csv(f) for f in files], ignore_index=True); Sd["county_code"] = Sd.county_idx.map(idx2code); Sd["loss_ym"] = Sd.date.str[:7]
    Sm = Sd.groupby(["county_code", "loss_ym"]).agg(sm0_p90_max=("sm0_p90", "max"), sm1_p90_max=("sm1_p90", "max"), sm0_frac42_max=("sm0_frac_ge42", "max"), sm1_frac42_max=("sm1_frac_ge42", "max"), sm1_frac36_max=("sm1_frac_ge36", "max"),
                                                     sat_days_l1=("sm1_frac_ge42", lambda s: int((s >= 0.2).sum())), sm1_p50_mean=("sm1_p50", "mean"), days=("date", "size")).reset_index()
    Sm = Sm[Sm.days >= 26].drop(columns="days"); Sm.to_csv(HERE / "county_month_soilm.csv", index=False); print("soil moisture county-months:", len(Sm), Sm[["sm1_p90_max", "sm1_frac42_max", "sat_days_l1"]].describe().round(3).T.to_string(), flush=True)
uni = pd.read_csv(M / "C_censored_rma/pilot_v3/universe_v3.csv.gz", low_memory=False, dtype={"county_code": str})
pw = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv").rename(columns={"p": "pheno_w"}); uni = uni.merge(pw, on=["group", "month"], how="left")
sd = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_stormday_weights.csv", dtype={"county_code": str}); uni = uni.merge(sd, on=["county_code", "loss_ym", "group"], how="left"); uni["pheno_w"] = uni.pheno_w_day.fillna(uni.pheno_w)
uni = uni.merge(A, on=["county_code", "loss_ym"], how="left")
if have_sm: uni = uni.merge(Sm, on=["county_code", "loss_ym"], how="left")
uni = uni[(uni.year >= 2004) & (uni.year <= 2022)].copy(); need = ["r7_max", "r14_max", "wet10_run_max", "wet10_days"] + (["sm1_p90_max", "sm1_frac42_max", "sat_days_l1", "sm0_frac42_max"] if have_sm else [])
print("missing shares:", uni[need].isna().mean().round(4).to_dict(), flush=True); uni = uni.dropna(subset=need).copy(); print("rows:", len(uni), flush=True)
wx = pd.read_csv(v1.R / "monthly_weather.csv"); dose = pd.read_csv(M / "C_censored_rma/pilot_v2/county_month_wind_dose.csv")
clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in ["w_max", "r_max", "h_max", "d_hours", "r_sum", "r_sum_lag1"]}; clim["w_era_nontc"] = clim["w_max"]
z = dose.w_h_p90.dropna().values; clim["w_h_p90"] = {"p50": float(np.quantile(z, .5)), "p95": float(np.quantile(z, .95)), "p99": float(np.quantile(z, .99))}
for h in need:
    v = uni[h].values; q50, q95, q99 = [float(np.quantile(v, p)) for p in (.5, .95, .99)]
    if q99 - q50 < 1e-6: q99 = q50 + max(float(v.max()) - q50, 1e-3) * 0.5
    clim[h] = {"p50": q50, "p95": q95, "p99": q99}
def fit_safe(model, df):
    model.fit(df)
    if all(torch.isfinite(v).all() for v in model.P.values()): return model
    X, G, R, PW = model.T(df); d = torch.tensor(df.d_obs.values); pos = torch.tensor(df.pos.values.astype(bool)); cs = torch.tensor(df.censor_c.values); P = model.init(); opt = torch.optim.Adam(list(P.values()), lr=0.02)
    for it in range(1500):
        opt.zero_grad(); loss = model.nll(P, X, G, R, PW, d, pos, cs); loss.backward(); opt.step()
    model.P = {k: v.detach().clone() for k, v in P.items()}; return model
BASE = ["w_h_p90", "w_era_nontc", "r_max", "r_sum", "r_sum_lag1"]
SETS = {"base_no_ponding": BASE, "aorc_temporal": BASE + ["r7_max", "r14_max", "wet10_run_max", "wet10_days"]}
if have_sm: SETS["soil_moisture"] = BASE + ["sm1_p90_max", "sm1_frac42_max", "sat_days_l1", "sm0_frac42_max"]; SETS["both"] = SETS["aorc_temporal"] + ["sm1_p90_max", "sm1_frac42_max", "sat_days_l1", "sm0_frac42_max"]
t0 = time.time(); P = uni.copy()
for name, haz in SETS.items():
    col = np.zeros(len(uni))
    for yr in sorted(uni.year.unique()):
        tr, te = uni.year != yr, uni.year == yr; col[te.values] = fit_safe(f4.Model4(haz, clim, 0.1, True, "learned"), uni[tr]).predict(uni[te])
    P[f"lc_{name}"] = col; print(f"{name} done [{time.time()-t0:.0f}s]", flush=True)
P.to_csv(HERE / "predictions.csv.gz", index=False, compression="gzip")
L = P.liability.values; obs = P.LC.values; tc = (P.w_h_p90 > 0).values; res = {"overall": {}, "nonTC_months": {}, "TC_months": {}, "nonTC_by_group": {}, "params_full": {}}
for name in SETS:
    p = P[f"lc_{name}"].values
    res["overall"][name] = {"pooled_ratio": float((p * L).sum() / P.I_weather.sum()), "wRMSE": f3.wrmse(obs, p, L), "wRMSE_zero": f3.wrmse(obs, np.zeros(len(P)), L)}
    res["nonTC_months"][name] = {"obs_M": float(P.I_weather[~tc].sum() / 1e6), "pred_M": float((p * L)[~tc].sum() / 1e6), "wRMSE": f3.wrmse(obs[~tc], p[~tc], L[~tc]), "wRMSE_zero": f3.wrmse(obs[~tc], np.zeros((~tc).sum()), L[~tc])}
    res["TC_months"][name] = {"ratio": float((p * L)[tc].sum() / P.I_weather[tc].sum()), "wRMSE": f3.wrmse(obs[tc], p[tc], L[tc])}
    res["nonTC_by_group"][name] = {g: {"obs_M": float(P.I_weather[(~tc) & (P.group == g).values].sum() / 1e6), "pred_M": float((p * L)[(~tc) & (P.group == g).values].sum() / 1e6)} for g in sorted(P.group.unique())}
    pr = fit_safe(f4.Model4(SETS[name], clim, 0.1, True, "learned"), uni).params(); res["params_full"][name] = {"theta_global": pr["theta_global"], "theta_vegetable": pr["theta_by_group"]["vegetable"], "theta_citrus": pr["theta_by_group"]["citrus"], "tau": pr["tau"]}
json.dump(res, open(HERE / "summary.json", "w"), indent=2, default=float); print(json.dumps({k: res[k] for k in ["overall", "nonTC_months", "TC_months"]}, indent=1, default=float))
for n, v in res["params_full"].items(): print(n, "theta_global", {a: round(b, 3) for a, b in v["theta_global"].items()}); print("   veg", {a: round(b, 3) for a, b in v["theta_vegetable"].items()})
