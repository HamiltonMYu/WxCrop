"""v4: structure C + RMA non-irrigated liability share modifier (time-varying). Refit, claim layer, daily product with per-year share, gate unchanged (Dz_season crop-free)."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
exec(open(HERE / "test_practice_modifier.py").read().split("def S_of(")[0].split("print(\"field-crop rows")[0])   # w with z_irr, nonirr_share; ex
mu_i, sd_i = float(np.nanmean(w.nonirr_share[ex])), float(np.nanstd(w.nonirr_share[ex]))
def S_of(x, df): th, rho, c, c2, c3 = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]), x[10], x[11]; return 1 - np.exp(-th[df.g.values] * np.maximum(df.D_phimean.values + c * df.F30.values, 0) ** rho * np.exp(c2 * df.z_H30.values + c3 * df.z_irr.values))
def loss(x, df): return float(np.sum(df.wt.values * (df.d.values - S_of(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
xf = minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(0.5), np.log(0.7), 0.1, 0.2], args=(w,), method="L-BFGS-B").x; th = np.exp(xf[:8]); rho, c, c2, c3 = float(np.exp(xf[8])), float(np.exp(xf[9])), float(xf[10]), float(xf[11])
print("v4 params: rho %.3f flash %.3f heat %.3f nonirr %.3f" % (rho, c, c2, c3))
w["eta"] = th[w.g.values] * np.maximum(w.D_phimean.values + c * w.F30.values, 0) ** rho * np.exp(c2 * w.z_H30.values + c3 * w.z_irr.values)
def nll(x, df): k = np.exp(x[df.g.values]); b = 1 / (1 + np.exp(-x[8 + df.g.values])); Pq = np.clip(1 - (1 - b) * np.exp(-k * df.eta.values), 1e-6, 1 - 1e-6); y = df.pos.values.astype(float); return -float(np.sum(y * np.log(Pq) + (1 - y) * np.log(1 - Pq)))
xc = minimize(nll, np.r_[np.zeros(8), np.full(8, -1.0)], args=(w,), method="L-BFGS-B").x; pred = np.full(len(w), np.nan)
for yr in sorted(w.year.unique()):
    tr, te = (w.year != yr).values, (w.year == yr).values; x_ = minimize(nll, np.r_[np.zeros(8), np.full(8, -1.0)], args=(w[tr],), method="L-BFGS-B").x; pred[te] = 1 - (1 - 1 / (1 + np.exp(-x_[8 + w[te].g.values]))) * np.exp(-np.exp(x_[w[te].g.values]) * w[te].eta.values)
y = w.pos.values.astype(float); claim = {"kappa_claim": {g: round(float(np.exp(xc[i])), 3) for i, g in enumerate(GROUPS)}, "baseline_claim_prob": {g: round(float(1 / (1 + np.exp(-xc[8 + i]))), 3) for i, g in enumerate(GROUPS)}, "loyo_brier": round(float(np.mean((pred[ex] - y[ex]) ** 2)), 4), "brier_climatology": round(float(np.mean((y[ex].mean() - y[ex]) ** 2)), 4)}; print("claim", claim["loyo_brier"], claim["brier_climatology"])
# product
z = dict(np.load(HERE / "daily_drought_2004_2026.npz", allow_pickle=True)); dn = pd.to_datetime(z["dates"]); cs = [str(x) for x in z["counties"]]; T, C = len(dn), len(cs)
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei120", "spei30", "zheat30"]); d["date"] = pd.to_datetime(d.date); d = d[d.date >= "2004-01-01"]; didx = {t: i for i, t in enumerate(dn)}; cidx = {x: i for i, x in enumerate(cs)}; ti, ci = d.date.map(didx).values, d.county_code.map(cidx).values
Dg = np.zeros((T, C), "float32"); Dg[ti, ci] = np.maximum(d.spei120.fillna(0), 0).values; F30g = np.zeros_like(Dg); F30g[ti, ci] = np.maximum(d.spei30.fillna(0), 0).values; H30g = np.zeros_like(Dg); H30g[ti, ci] = d.zheat30.fillna(0).values
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = np.minimum(dn.dayofyear.values, 365); ins = dn.month.isin([4, 5, 6, 7, 8, 9]); fl = dn.month.isin([6, 7, 8, 9]); yrs = dn.year.values; muh, sdh = float(np.nanmean(w[ex].H30)), float(np.nanstd(w[ex].H30))
share = pg.pivot_table(index=["county_code", "year"], columns="group", values="nonirr_share"); S = np.zeros((T, C, len(GROUPS)), "float32"); NI = np.full((T, C, len(GROUPS)), np.nan, "float32")
for gi, g in enumerate(GROUPS):
    phi = ph[g].values[doy - 1].clip(0.02, 1)
    for yv in np.unique(yrs):
        idx = np.where((yrs == yv) & ins)[0]
        if len(idx) == 0: continue
        yv_eff = min(int(yv), int(share.index.get_level_values("year").max())); sh = np.array([share[g].get((cc, yv_eff), np.nan) if g in share.columns else np.nan for cc in cs]); shz = np.where(np.isfinite(sh), (sh - mu_i) / sd_i, 0.0)
        run = np.cumsum(Dg[idx] * phi[idx, None], axis=0) / np.arange(1, len(idx) + 1)[:, None]; f30 = np.maximum.accumulate(np.where(fl[idx, None], F30g[idx] * phi[idx, None], 0), axis=0); h30 = np.maximum.accumulate(np.where(fl[idx, None], H30g[idx] * phi[idx, None], 0), axis=0)
        S[idx, :, gi] = 1 - np.exp(-th[gi] * (run + c * f30) ** rho * np.exp(c2 * (h30 - muh) / sdh + c3 * shz[None, :])); NI[idx, :, gi] = sh[None, :]; off = np.where((yrs == yv) & ~ins & (dn.month > 9))[0]
        if len(off): S[off, :, gi] = S[idx[-1], :, gi]; NI[off, :, gi] = sh[None, :]
z["S"] = S; z["nonirr_share"] = NI; z["formula"] = f"v4: crop dose = season-to-date mean(phi*SPEI120+) + {c:.2f}*season max(phi*SPEI30+); S_g = 1-exp(-theta_g dose^{rho:.2f} exp({c2:.3f} z_heat + {c3:.3f} z_nonirrigated_share)); gate Dz_season crop-free"
np.savez_compressed(HERE / "daily_drought_2004_2026.npz", **z)
P = json.load(open(HERE / "fit_D_season_spei120.json")); P["params_v3"] = P["params"]; P["params"] = {"structure": "C + non-irrigated share", "rho": rho, "flash_share_c": c, "heat_coef": c2, "nonirr_coef": c3, "nonirr_z_stats": [mu_i, sd_i], "H30_z_stats": [muh, sdh], "theta": {g: float(th[i]) for i, g in enumerate(GROUPS)}}; P["claim_layer_v3"] = P["claim_layer"]; P["claim_layer"] = claim
json.dump(P, open(HERE / "fit_D_season_spei120.json", "w"), indent=1, default=float); print("v4 product rebuilt DONE")
