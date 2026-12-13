#!/usr/bin/env python3
"""Monthly aggregation of the daily parcel-flood summaries + v5 model test with the new hazards (policy.json)."""
import glob, json, math, sys, time, numpy as np, pandas as pd, torch
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
sys.path.insert(0, str(M / "C_censored_rma/pilot_v4")); sys.path.insert(0, str(M / "C_censored_rma/pilot_v3")); sys.path.insert(0, str(M / "C_censored_rma/pilot"))
import fit_v4 as f4; f3 = f4.f3; v1 = f3.v1
torch.set_default_dtype(torch.float64)
# --- monthly features
D = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(HERE / "daily/*.csv.gz")))], ignore_index=True)
feats = json.loads((v1.R.parent.parent / "Florida_Agriculture/causal_inference/exposure_pilot_2026-09-05/run_manifest.json").read_text()) if False else None
# county index -> county_code via the panel's county feature order (Weather_Counties county_domain order)
sys.path.insert(0, "/path/to/WxCrop"); from Agents.Weather_Counties import county_domain
features, _, _ = county_domain(); idx2code = {i + 1: f["properties"]["COUNTY"] for i, f in enumerate(features)}
D["county_code"] = D.county_idx.map(idx2code); D["loss_ym"] = D.date.str[:7]
D = D[D.coverage >= 0.99]
Mo = D.groupby(["county_code", "loss_ym"]).agg(ag_frac_ge50_max=("ag_frac_ge50", "max"), ag_frac_ge100_max=("ag_frac_ge100", "max"), ag_frac_ge25_max=("ag_frac_ge25", "max"), ag_p90_mm_max=("ag_p90_mm", "max"),
                                                flood_days_ge50=("ag_frac_ge50", lambda s: int((s >= 0.10).sum())), wet24_frac_max=("ag_wet24_frac", "max"), all_frac_ge50_max=("all_frac_ge50", "max"), days=("date", "size")).reset_index()
Mo = Mo[Mo.days >= 26]; Mo.to_csv(HERE / "county_month_parcel_flood.csv", index=False)
print("monthly rows:", len(Mo), "| quantiles ag_frac_ge50_max:", Mo.ag_frac_ge50_max.quantile([.5, .9, .99]).round(3).to_dict(), "| ag_p90_mm_max:", Mo.ag_p90_mm_max.quantile([.5, .9, .99]).round(1).to_dict(), flush=True)
# --- universe
uni = pd.read_csv(M / "C_censored_rma/pilot_v3/universe_v3.csv.gz", low_memory=False, dtype={"county_code": str})
pw = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv").rename(columns={"p": "pheno_w"}); uni = uni.merge(pw, on=["group", "month"], how="left")
sd = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_stormday_weights.csv", dtype={"county_code": str}); uni = uni.merge(sd, on=["county_code", "loss_ym", "group"], how="left"); uni["pheno_w"] = uni.pheno_w_day.fillna(uni.pheno_w)
uni = uni.merge(Mo.drop(columns="days"), on=["county_code", "loss_ym"], how="left")
uni = uni[(uni.year >= 2004) & (uni.year <= 2022)].copy(); miss = uni.ag_frac_ge50_max.isna().mean(); uni = uni[uni.ag_frac_ge50_max.notna()].copy()
print("rows 2004-2022:", len(uni), "missing new feature share:", round(float(miss), 4), flush=True)
wx = pd.read_csv(v1.R / "monthly_weather.csv"); dose = pd.read_csv(M / "C_censored_rma/pilot_v2/county_month_wind_dose.csv")
clim = {h: {q: float(wx[h].quantile(p)) for q, p in [("p50", .5), ("p95", .95), ("p99", .99)]} for h in ["w_max", "r_max", "h_max", "d_hours", "r_sum", "r_sum_lag1"]}; clim["w_era_nontc"] = clim["w_max"]
z = dose.w_h_p90.dropna().values; clim["w_h_p90"] = {"p50": float(np.quantile(z, .5)), "p95": float(np.quantile(z, .95)), "p99": float(np.quantile(z, .99))}
# fixed, physically scaled normalisation for the sparse flood features (data quantiles are degenerate: p50 = 0)
clim.update({"ag_frac_ge50_max": {"p50": 0.0, "p95": 0.02, "p99": 0.10}, "ag_frac_ge100_max": {"p50": 0.0, "p95": 0.01, "p99": 0.05}, "ag_frac_ge25_max": {"p50": 0.0, "p95": 0.05, "p99": 0.20},
             "ag_p90_mm_max": {"p50": 2.0, "p95": 20.0, "p99": 60.0}, "flood_days_ge50": {"p50": 0.0, "p95": 1.0, "p99": 5.0}, "wet24_frac_max": {"p50": 0.0, "p95": 0.02, "p99": 0.10}, "all_frac_ge50_max": {"p50": 0.0, "p95": 0.02, "p99": 0.10}})
def fit_safe(model, df):
    """LBFGS can diverge to NaN on sparse features; retry with Adam if any parameter is non-finite."""
    model.fit(df)
    if all(torch.isfinite(v).all() for v in model.P.values()): return model
    X, G, R, PW = model.T(df); d = torch.tensor(df.d_obs.values); pos = torch.tensor(df.pos.values.astype(bool)); cs = torch.tensor(df.censor_c.values)
    P = model.init(); opt = torch.optim.Adam(list(P.values()), lr=0.02)
    for it in range(1500):
        opt.zero_grad(); loss = model.nll(P, X, G, R, PW, d, pos, cs); loss.backward(); opt.step()
    model.P = {k: v.detach().clone() for k, v in P.items()}; model.refit_adam = True; return model
BASE = ["w_h_p90", "w_era_nontc", "r_max", "r_sum", "r_sum_lag1"]
SETS = {"v5_full": BASE + ["h_max", "d_hours"], "parcel_flood_frac": BASE + ["ag_frac_ge50_max", "flood_days_ge50"], "parcel_flood_p90": BASE + ["ag_p90_mm_max", "ag_frac_ge100_max"], "parcel_flood_all": BASE + ["ag_frac_ge50_max", "ag_frac_ge100_max", "ag_p90_mm_max", "flood_days_ge50", "wet24_frac_max"], "no_ponding": BASE}
t0 = time.time(); P = uni.copy()
for name, haz in SETS.items():
    col = np.zeros(len(uni))
    for yr in sorted(uni.year.unique()):
        tr, te = uni.year != yr, uni.year == yr; col[te.values] = fit_safe(f4.Model4(haz, clim, 0.1, True, "learned"), uni[tr]).predict(uni[te])
    P[f"lc_{name}"] = col; print(f"{name} done [{time.time()-t0:.0f}s]", flush=True)
P.to_csv(HERE / "predictions.csv.gz", index=False, compression="gzip")
L = P.liability.values; obs = P.LC.values; tc = (P.w_h_p90 > 0).values; res = {"overall": {}, "nonTC_months": {}, "TC_months": {}, "by_group_nonTC": {}, "params_full": {}}
for name in SETS:
    p = P[f"lc_{name}"].values
    res["overall"][name] = {"pooled_ratio": float((p * L).sum() / P.I_weather.sum()), "wRMSE": f3.wrmse(obs, p, L)}
    res["nonTC_months"][name] = {"obs_M": float(P.I_weather[~tc].sum() / 1e6), "pred_M": float((p * L)[~tc].sum() / 1e6), "wRMSE": f3.wrmse(obs[~tc], p[~tc], L[~tc]), "wRMSE_zero": f3.wrmse(obs[~tc], np.zeros((~tc).sum()), L[~tc])}
    res["TC_months"][name] = {"ratio": float((p * L)[tc].sum() / P.I_weather[tc].sum()), "wRMSE": f3.wrmse(obs[tc], p[tc], L[tc])}
    res["by_group_nonTC"][name] = {g: float((p * L)[(~tc) & (P.group == g).values].sum() / max(P.I_weather[(~tc) & (P.group == g).values].sum(), 1)) for g in sorted(P.group.unique())}
for name in ["v5_full", "parcel_flood_all"]:
    pr = fit_safe(f4.Model4(SETS[name], clim, 0.1, True, "learned"), uni).params(); res["params_full"][name] = {"tau": pr["tau"], "theta_global": pr["theta_global"], "theta_vegetable": pr["theta_by_group"]["vegetable"], "theta_citrus": pr["theta_by_group"]["citrus"], "theta_sugarcane": pr["theta_by_group"]["sugarcane"]}
# non-TC months with the largest observed indemnity: did the new feature see them?
top = P[~tc].groupby(["county_code", "loss_ym"]).agg(obs=("I_weather", "sum"), v5=("lc_v5_full", lambda s: float((s * P.loc[s.index, "liability"]).sum())), new=("lc_parcel_flood_all", lambda s: float((s * P.loc[s.index, "liability"]).sum())), ag_frac=("ag_frac_ge50_max", "max"), h_max=("h_max", "max"), r_max=("r_max", "max")).sort_values("obs", ascending=False).head(15)
res["top_nonTC_county_months"] = top.round(2).reset_index().to_dict(orient="records")
json.dump(res, open(HERE / "summary.json", "w"), indent=2, default=float); print(json.dumps({k: res[k] for k in ["overall", "nonTC_months", "TC_months", "params_full"]}, indent=1, default=float)); print(top.round(2).to_string())
