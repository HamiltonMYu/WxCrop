"""v2 season model: S_g = 1-exp(-theta_g D_phimean^rho exp(c1 z_F30 [+ c2 z_H30])). Joint test of F30 & H30 (within-county permutation), adopt per rule, refit claim layer, rebuild daily product with running season-to-date F30/H30."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
exec(open(HERE / "test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0])   # builds w with z_F30, z_H30, ex
print("corr(z_F30, z_H30) among exposed: %.2f" % spearmanr(w[ex].z_F30, w[ex].z_H30)[0])
def S_of(x, df, mods): th, rho = np.exp(x[:8]), np.exp(x[8]); mult = np.exp(sum(x[9 + j] * df[m].values for j, m in enumerate(mods))) if mods else 1.0; return 1 - np.exp(-th[df.g.values] * df.D_phimean.values ** rho * mult)
def loss(x, df, mods): return float(np.sum(df.wt.values * (df.d.values - S_of(x, df, mods)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, mods, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(0.6), np.zeros(len(mods))] if x0 is None else x0, args=(df, mods), method="L-BFGS-B").x
def loyo(df, mods):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], mods), df[te], mods)
    return pred
def metrics(pred):
    r = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d[ex] * w.liability[ex]).sum()), 3)}
    for g in ("peanut", "cotton", "grain_oilseed"): m = ex & (w.group == g).values; r[g] = round(float(spearmanr(pred[m], w.d[m])[0]), 3)
    return r
rng = np.random.default_rng(1); out = {}; mods = ["z_F30", "z_H30"]; xj = fit(w, mods)
for j, mod in enumerate(mods):
    obs = float(xj[9 + j]); null = []
    for _ in range(100):
        a = w.copy(); a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values)); null.append(float(fit(a, mods, x0=xj)[9 + j]))
    out[f"joint_{mod}"] = {"coef": round(obs, 3), "perm_p95": round(float(np.quantile(np.abs(null), 0.95)), 3), "p": float((np.abs(null) >= abs(obs)).mean())}; print("joint", mod, out[f"joint_{mod}"])
out["loyo_F30_only"] = metrics(loyo(w, ["z_F30"])); out["loyo_F30_H30"] = metrics(loyo(w, mods)); print("LOYO F30 only", out["loyo_F30_only"], "| F30+H30", out["loyo_F30_H30"])
keep = ["z_F30"] + (["z_H30"] if out["joint_z_H30"]["p"] <= 0.05 and out["joint_z_H30"]["coef"] > 0 and out["loyo_F30_H30"]["spearman_exposed"] >= out["loyo_F30_only"]["spearman_exposed"] else [])
xf = fit(w, keep); th = np.exp(xf[:8]); rho = float(np.exp(xf[8])); coefs = {m: float(xf[9 + j]) for j, m in enumerate(keep)}
stats = {m: (float(np.nanmean(w[ex][m[2:]])), float(np.nanstd(w[ex][m[2:]]))) for m in keep}
out["adopted"] = {"mods": keep, "coefs": coefs, "rho": rho, "theta": {g: float(th[i]) for i, g in enumerate(GROUPS)}, "z_stats_raw": stats}; print("adopted", keep, coefs, "rho", round(rho, 3))
# claim layer on v2 eta
w["eta"] = th[w.g.values] * w.D_phimean.values ** rho * np.exp(sum(coefs[m] * w[m].values for m in keep))
def nll(x, df): k = np.exp(x[df.g.values]); b = 1 / (1 + np.exp(-x[8 + df.g.values])); Pq = np.clip(1 - (1 - b) * np.exp(-k * df.eta.values), 1e-6, 1 - 1e-6); y = df.pos.values.astype(float); return -float(np.sum(y * np.log(Pq) + (1 - y) * np.log(1 - Pq)))
xc = minimize(nll, np.r_[np.zeros(8), np.full(8, -1.0)], args=(w,), method="L-BFGS-B").x; pred = np.full(len(w), np.nan)
for yr in sorted(w.year.unique()):
    tr, te = (w.year != yr).values, (w.year == yr).values; x_ = minimize(nll, np.r_[np.zeros(8), np.full(8, -1.0)], args=(w[tr],), method="L-BFGS-B").x; pred[te] = 1 - (1 - 1 / (1 + np.exp(-x_[8 + w[te].g.values]))) * np.exp(-np.exp(x_[w[te].g.values]) * w[te].eta.values)
y = w.pos.values.astype(float); out["claim_layer"] = {"kappa_claim": {g: round(float(np.exp(xc[i])), 3) for i, g in enumerate(GROUPS)}, "baseline_claim_prob": {g: round(float(1 / (1 + np.exp(-xc[8 + i]))), 3) for i, g in enumerate(GROUPS)}, "loyo_brier": round(float(np.mean((pred[ex] - y[ex]) ** 2)), 4), "brier_climatology": round(float(np.mean((y[ex].mean() - y[ex]) ** 2)), 4)}; print("claim", out["claim_layer"]["loyo_brier"], out["claim_layer"]["brier_climatology"])
# daily product v2
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", "spei120", "spei30", "zheat30"]); d["date"] = pd.to_datetime(d.date); d = d[d.date >= "2004-01-01"].sort_values(["county_code", "date"]).reset_index(drop=True)
cs = sorted(d.county_code.unique()); dn = pd.DatetimeIndex(sorted(d.date.unique())); T, C = len(dn), len(cs); cidx = {c: i for i, c in enumerate(cs)}; didx = {t: i for i, t in enumerate(dn)}; ti, ci = d.date.map(didx).values, d.county_code.map(cidx).values
Dg = np.zeros((T, C), "float32"); Dg[ti, ci] = np.maximum(d.spei120.fillna(0), 0).values; F30g = np.zeros((T, C), "float32"); F30g[ti, ci] = np.maximum(d.spei30.fillna(0), 0).values; H30g = np.zeros((T, C), "float32"); H30g[ti, ci] = d.zheat30.fillna(0).values
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = np.minimum(dn.dayofyear.values, 365); inseason = dn.month.isin([4, 5, 6, 7, 8, 9]); flashseason = dn.month.isin([6, 7, 8, 9]); yrs = dn.year.values
S = np.zeros((T, C, len(GROUPS)), "float32")
for gi, g in enumerate(GROUPS):
    phi = ph[g].values[doy - 1].clip(0.02, 1)
    for y in np.unique(yrs):
        idx = np.where((yrs == y) & inseason)[0]
        if len(idx) == 0: continue
        run = np.cumsum(Dg[idx] * phi[idx, None], axis=0) / np.arange(1, len(idx) + 1)[:, None]
        f30 = np.maximum.accumulate(np.where(flashseason[idx, None], F30g[idx] * phi[idx, None], 0), axis=0); h30 = np.maximum.accumulate(np.where(flashseason[idx, None], H30g[idx] * phi[idx, None], 0), axis=0)
        mult = np.exp(coefs.get("z_F30", 0) * (f30 - stats.get("z_F30", (0, 1))[0]) / stats.get("z_F30", (0, 1))[1] + coefs.get("z_H30", 0) * ((h30 - stats["z_H30"][0]) / stats["z_H30"][1] if "z_H30" in coefs else 0))
        S[idx, :, gi] = 1 - np.exp(-th[gi] * run ** rho * mult); off = np.where((yrs == y) & ~inseason & (dn.month > 9))[0]
        if len(off): S[off, :, gi] = S[idx[-1], :, gi]
np.savez_compressed(HERE / "daily_drought_2004_2026.npz", dates=dn.strftime("%Y-%m-%d").values, counties=np.array(cs), groups=np.array(GROUPS), D=Dg, S=S, F30=F30g, formula=f"v2: D = max(SPEI-120,0); S_g = 1-exp(-theta_g (season-to-date mean phi*D)^rho * exp(sum c z)), flash modifiers {keep} = season-to-date max of phi*SPEI-30 deficit (and phi*zheat30), z-scored on exposed season rows")
P = json.load(open(HERE / "fit_D_season_spei120.json")); P["v1_params"] = P.get("params"); P["params"] = {"Dcol": "D_phimean", "rho": rho, "theta": out["adopted"]["theta"], "flash_mods": keep, "flash_coefs": coefs, "flash_z_stats": stats}; P["claim_layer_v1"] = P.get("claim_layer"); P["claim_layer"] = out["claim_layer"]; P["v2_tests"] = {k: v for k, v in out.items() if k.startswith("joint") or k.startswith("loyo")}
json.dump(P, open(HERE / "fit_D_season_spei120.json", "w"), indent=1, default=float); json.dump(out, open(HERE / "finalize_v2.json", "w"), indent=1, default=float); print("product v2 rebuilt", S.shape, "DONE")
