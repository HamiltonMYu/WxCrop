"""Adopt structure C: dose = D_phimean(120 d) + c*F30 (slow + flash deficit), rho free, heat multiplier exp(c2 zH30). Permutation for c2 (within county, 100) and for the flash share c (shuffle F30 within county). Claim layer, daily product, params."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
exec(open(HERE / "test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0]); ex = ((w.D_phimean > 0) | (w.F30 > 0)).values
def S_of(x, df): th, rho, c, c2 = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]), x[10]; return 1 - np.exp(-th[df.g.values] * np.maximum(df.D_phimean.values + c * df.F30.values, 0) ** rho * np.exp(c2 * df.z_H30.values))
def loss(x, df): return float(np.sum(df.wt.values * (df.d.values - S_of(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(0.5), np.log(0.7), 0.1] if x0 is None else x0, args=(df,), method="L-BFGS-B").x
xf = fit(w); th = np.exp(xf[:8]); rho = float(np.exp(xf[8])); c = float(np.exp(xf[9])); c2 = float(xf[10]); rng = np.random.default_rng(2); nullH, nullF = [], []
for _ in range(100):
    a = w.copy(); a["z_H30"] = a.groupby("county_code").z_H30.transform(lambda s: rng.permutation(s.values)); nullH.append(float(fit(a, x0=xf)[10]))
    b = w.copy(); b["F30"] = b.groupby("county_code").F30.transform(lambda s: rng.permutation(s.values)); nullF.append(float(np.exp(fit(b, x0=xf)[9])))
out = {"params": {"rho": rho, "flash_share_c": c, "heat_coef": c2, "theta": {g: float(th[i]) for i, g in enumerate(GROUPS)}, "H30_z_stats": [float(np.nanmean(w[ex].H30)), float(np.nanstd(w[ex].H30))]},
       "perm_heat": {"obs": round(c2, 3), "p95_abs": round(float(np.quantile(np.abs(nullH), 0.95)), 3), "p": float((np.abs(nullH) >= abs(c2)).mean())}, "perm_flash_share": {"obs": round(c, 3), "null_p95": round(float(np.quantile(nullF, 0.95)), 3), "p": float((np.array(nullF) >= c).mean())}}
print("params rho %.3f c %.3f heat %.3f | perm heat" % (rho, c, c2), out["perm_heat"], "| perm flash", out["perm_flash_share"])
w["eta"] = th[w.g.values] * np.maximum(w.D_phimean.values + c * w.F30.values, 0) ** rho * np.exp(c2 * w.z_H30.values)
def nll(x, df): k = np.exp(x[df.g.values]); b = 1 / (1 + np.exp(-x[8 + df.g.values])); Pq = np.clip(1 - (1 - b) * np.exp(-k * df.eta.values), 1e-6, 1 - 1e-6); y = df.pos.values.astype(float); return -float(np.sum(y * np.log(Pq) + (1 - y) * np.log(1 - Pq)))
xc = minimize(nll, np.r_[np.zeros(8), np.full(8, -1.0)], args=(w,), method="L-BFGS-B").x; pred = np.full(len(w), np.nan)
for yr in sorted(w.year.unique()):
    tr, te = (w.year != yr).values, (w.year == yr).values; x_ = minimize(nll, np.r_[np.zeros(8), np.full(8, -1.0)], args=(w[tr],), method="L-BFGS-B").x; pred[te] = 1 - (1 - 1 / (1 + np.exp(-x_[8 + w[te].g.values]))) * np.exp(-np.exp(x_[w[te].g.values]) * w[te].eta.values)
y = w.pos.values.astype(float); out["claim_layer"] = {"kappa_claim": {g: round(float(np.exp(xc[i])), 3) for i, g in enumerate(GROUPS)}, "baseline_claim_prob": {g: round(float(1 / (1 + np.exp(-xc[8 + i]))), 3) for i, g in enumerate(GROUPS)}, "loyo_brier": round(float(np.mean((pred[ex] - y[ex]) ** 2)), 4), "brier_climatology": round(float(np.mean((y[ex].mean() - y[ex]) ** 2)), 4)}; print("claim", out["claim_layer"]["loyo_brier"], out["claim_layer"]["brier_climatology"])
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei120", "spei30", "zheat30"]); d["date"] = pd.to_datetime(d.date); d = d[d.date >= "2004-01-01"].sort_values(["county_code", "date"]).reset_index(drop=True)
cs = sorted(d.county_code.unique()); dn = pd.DatetimeIndex(sorted(d.date.unique())); T, C = len(dn), len(cs); cidx = {cc: i for i, cc in enumerate(cs)}; didx = {t: i for i, t in enumerate(dn)}; ti, ci = d.date.map(didx).values, d.county_code.map(cidx).values
Dg = np.zeros((T, C), "float32"); Dg[ti, ci] = np.maximum(d.spei120.fillna(0), 0).values; F30g = np.zeros((T, C), "float32"); F30g[ti, ci] = np.maximum(d.spei30.fillna(0), 0).values; H30g = np.zeros((T, C), "float32"); H30g[ti, ci] = d.zheat30.fillna(0).values
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = np.minimum(dn.dayofyear.values, 365); inseason = dn.month.isin([4, 5, 6, 7, 8, 9]); flash = dn.month.isin([6, 7, 8, 9]); yrs = dn.year.values; mu, sd = out["params"]["H30_z_stats"]
S = np.zeros((T, C, len(GROUPS)), "float32"); DOSE = np.zeros((T, C), "float32")
for gi, g in enumerate(GROUPS):
    phi = ph[g].values[doy - 1].clip(0.02, 1)
    for yv in np.unique(yrs):
        idx = np.where((yrs == yv) & inseason)[0]
        if len(idx) == 0: continue
        run = np.cumsum(Dg[idx] * phi[idx, None], axis=0) / np.arange(1, len(idx) + 1)[:, None]; f30 = np.maximum.accumulate(np.where(flash[idx, None], F30g[idx] * phi[idx, None], 0), axis=0); h30 = np.maximum.accumulate(np.where(flash[idx, None], H30g[idx] * phi[idx, None], 0), axis=0)
        dose = run + c * f30; S[idx, :, gi] = 1 - np.exp(-th[gi] * dose ** rho * np.exp(c2 * (h30 - mu) / sd)); off = np.where((yrs == yv) & ~inseason & (dn.month > 9))[0]
        if len(off): S[off, :, gi] = S[idx[-1], :, gi]
        if g == "peanut": DOSE[idx] = dose; DOSE[off] = dose[-1] if len(off) else 0
np.savez_compressed(HERE / "daily_drought_2004_2026.npz", dates=dn.strftime("%Y-%m-%d").values, counties=np.array(cs), groups=np.array(GROUPS), D=Dg, S=S, F30=F30g, dose_peanut=DOSE, formula=f"v3: weather-only D = max(SPEI-120,0) [gate]; crop dose = season-to-date mean(phi*D) + {c:.2f} * season-to-date max(phi*SPEI-30 deficit, Jun-Sep); S_g = 1-exp(-theta_g dose^{rho:.2f} exp({c2:.3f} z(max phi*zheat30)))")
P = json.load(open(HERE / "fit_D_season_spei120.json")); P["params_v3_pre_AU"] = P.get("params"); P["claim_layer_v3_pre_AU"] = P.get("claim_layer"); P["params"] = {"structure": "C: dose = D_phimean + c*F30, heat multiplier", **out["params"]}; P["claim_layer"] = out["claim_layer"]; P["v3_perm"] = {"heat": out["perm_heat"], "flash_share": out["perm_flash_share"]}
json.dump(P, open(HERE / "fit_D_season_spei120.json", "w"), indent=1, default=float); json.dump(out, open(HERE / "finalize_v3.json", "w"), indent=1, default=float); print("product v3 rebuilt DONE")
