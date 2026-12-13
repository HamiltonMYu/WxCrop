"""Crop layer on F_freeze = max(T_design(p05) - Tmin_cold, 0): theta_g, gamma (LOYO, winter rows), pre-declared interaction candidates with within-county permutation (prior warmth, wind, duration), claim layer (k_g, b_g), calibration table for the agent gate."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; IP = M / "_inputs"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
n = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}); n["date"] = pd.to_datetime(n.date); n["loss_ym"] = n.date.dt.strftime("%Y-%m")
clim = pd.read_csv(HERE / "county_design_temperature.csv", dtype={"county_code": str}); n = n.merge(clim[["county_code", "p05"]], on="county_code"); n["F"] = np.maximum(n.p05 - n.tmin_cold, 0)
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); cs = list(z["counties"]); gust = pd.DataFrame(np.nan_to_num(z["values"][..., 0]), index=dz, columns=cs); gust.index.name = "date"
g_long = gust.stack().rename("gust").reset_index().rename(columns={"level_1": "county_code"}); n = n.merge(g_long, on=["date", "county_code"], how="left")
n["warm_prev"] = n.tmax_prev24_mean  # daytime max before the night
mon = n.groupby(["county_code", "loss_ym"]).apply(lambda d: pd.Series({"F": d.F.max(), "warm_prev_at_peak": float(d.loc[d.F.idxmax(), "warm_prev"]) if d.F.max() > 0 else np.nan, "gust_at_peak": float(d.loc[d.F.idxmax(), "gust"]) if d.F.max() > 0 else np.nan, "hours0_at_peak": float(d.loc[d.F.idxmax(), "hours0_cold"]) if d.F.max() > 0 else 0.0, "nights_F_pos": int((d.F > 0).sum())})).reset_index()
cg = pd.read_csv(HERE / "rma_freeze_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); cg = cg.merge(mon, on=["county_code", "loss_ym"], how="left").fillna({"F": 0, "nights_F_pos": 0, "hours0_at_peak": 0})
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
w = cg[cg.month.isin([11, 12, 1, 2, 3])].copy(); w["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]; w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True)
zz = lambda x: (x - np.nanmean(x)) / np.nanstd(x)
w["z_warm"] = zz(w.warm_prev_at_peak).fillna(0); w["z_gust"] = zz(np.log1p(w.gust_at_peak)).fillna(0); w["z_hours"] = zz(w.hours0_at_peak).fillna(0)
def eta(x, df, mod=None):
    th, gamma = np.exp(x[:8]), np.exp(x[8]); e = th[df.g.values] * df.phi.values ** gamma * df.F.values
    return e * np.exp(x[9] * df[mod].values) if mod else e
def S_of(x, df, mod=None): return 1 - np.exp(-eta(x, df, mod))
def loss(x, df, mod=None): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, mod)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, mod=None, x0=None): return minimize(loss, (np.r_[np.full(8, np.log(0.05)), np.log(0.5)] if mod is None else np.r_[np.full(8, np.log(0.05)), np.log(0.5), 0.0]) if x0 is None else x0, args=(df, mod), method="L-BFGS-B").x
def loyo(df, mod=None):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], mod), df[te], mod)
    return pred
ex = (w.F > 0).values
def metrics(pred):
    r = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d_f[ex])[0]), 3), "ratio_exposed": round(float((pred[ex] * w.liability[ex]).sum() / (w.d_f[ex] * w.liability[ex]).sum()), 3)}
    for g in ("citrus", "vegetable", "other_fruit"):
        m = ex & (w.group == g).values; r[g] = (round(float(spearmanr(pred[m], w.d_f[m])[0]), 3), round(float((pred[m] * w.liability[m]).sum() / max((w.d_f[m] * w.liability[m]).sum(), 1)), 2))
    return r
out = {"n_winter_rows": int(len(w)), "n_exposed": int(ex.sum())}
base_pred = loyo(w); out["base_loyo"] = metrics(base_pred); xf = fit(w); th, gamma = np.exp(xf[:8]), float(np.exp(xf[8]))
out["params"] = {"theta": {g: round(float(th[i]), 4) for i, g in enumerate(GROUPS)}, "gamma": round(gamma, 3), "F_def": "max(T_design_p05 - Tmin_coldest_cell, 0) degC, nightly; month max for RMA", "note": "theta is per degC of design-exceedance"}
print("base", out["base_loyo"], out["params"])
rng = np.random.default_rng(0)
for mod in ("z_warm", "z_gust", "z_hours"):
    pm = loyo(w, mod); xm = fit(w, mod); obs = float(xm[9]); null = []
    for _ in range(100):
        a = w.copy(); a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values)); null.append(float(fit(a, mod, x0=xm)[9]))
    out[f"interaction_{mod}"] = {"coef": round(obs, 3), "perm_p95_abs": round(float(np.quantile(np.abs(null), 0.95)), 3), "p": float((np.abs(null) >= abs(obs)).mean()), "loyo": metrics(pm)}; print(mod, out[f"interaction_{mod}"])
# claim layer
w["eta"] = eta(xf, w)
def nll(x, df):
    k = np.exp(x[df.g.values]); b = 1 / (1 + np.exp(-x[8 + df.g.values])); P = np.clip(1 - (1 - b) * np.exp(-k * df.eta.values), 1e-6, 1 - 1e-6); y = df.pos.values.astype(float); return -float(np.sum(y * np.log(P) + (1 - y) * np.log(1 - P)))
xc = minimize(nll, np.r_[np.zeros(8), np.full(8, -2.5)], args=(w,), method="L-BFGS-B").x; k = np.exp(xc[:8]); b = 1 / (1 + np.exp(-xc[8:]))
predP = np.full(len(w), np.nan)
for yr in sorted(w.year.unique()):
    tr, te = (w.year != yr).values, (w.year == yr).values; x_ = minimize(nll, np.r_[np.zeros(8), np.full(8, -2.5)], args=(w[tr],), method="L-BFGS-B").x; kk = np.exp(x_[w[te].g.values]); bb = 1 / (1 + np.exp(-x_[8 + w[te].g.values])); predP[te] = 1 - (1 - bb) * np.exp(-kk * w[te].eta.values)
y = w.pos.values.astype(float); dec = pd.qcut(predP[ex], 8, duplicates="drop"); cal = pd.DataFrame({"pred": predP[ex], "obs": y[ex], "dec": dec}).groupby("dec", observed=True).agg(n=("obs", "size"), pred=("pred", "mean"), obs=("obs", "mean")).round(3)
out["claim_layer"] = {"kappa_claim": {g: round(float(k[i]), 3) for i, g in enumerate(GROUPS)}, "baseline_claim_prob": {g: round(float(b[i]), 3) for i, g in enumerate(GROUPS)}, "loyo_brier_exposed": round(float(np.mean((predP[ex] - y[ex]) ** 2)), 4), "brier_climatology_exposed": round(float(np.mean((y[ex].mean() - y[ex]) ** 2)), 4), "calibration": cal.reset_index().assign(dec=lambda d: d.dec.astype(str)).to_dict("records")}
print("claim layer", out["claim_layer"]["kappa_claim"], "Brier", out["claim_layer"]["loyo_brier_exposed"], "vs", out["claim_layer"]["brier_climatology_exposed"]); print(cal.to_string())
# gate table: county-month P(any freeze claim) by F (all groups pooled, winter)
cm = w.groupby(["county_code", "loss_ym"]).agg(F=("F", "max"), pos=("pos", "max"), I=("I_freeze", "sum")).reset_index(); cm["big"] = cm.I > 1e5; bins = [-1e-9, 1e-9, 1, 2, 3, 5, 99]; cm["bin"] = pd.cut(cm.F, bins)
gate = cm.groupby("bin", observed=True).agg(n=("pos", "size"), p_claim=("pos", "mean"), p_claim_gt100k=("big", "mean")).round(3); gate.reset_index().assign(bin=lambda d: d.bin.astype(str)).to_csv(HERE / "F_calibration_table.csv", index=False); print(gate.to_string())
json.dump(out, open(HERE / "fit_freeze_layer.json", "w"), indent=1, default=float); print("DONE")
