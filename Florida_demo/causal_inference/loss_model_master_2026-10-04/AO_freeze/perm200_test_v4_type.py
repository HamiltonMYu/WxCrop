import json, glob, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02")
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
W = np.load(HERE / "era5_county_weights.npz"); Wm = W["W"]; codes = [str(c) for c in W["county_codes"]]
rows = []
for f in sorted(glob.glob(str(HERE / "era5_t2m/*_type.npz"))):
    z = np.load(f); dates = pd.to_datetime(z["dates"]); DH, DPD, TP = z["degh_below_design"], z["dpd_coldest_hour"], z["tmax_prev24"]
    okd = np.isfinite(DH[:, 0, 0])
    for ci, cc in enumerate(codes):
        m = Wm[ci] > 0; w = Wm[ci][m] / Wm[ci][m].sum()
        rows.append(pd.DataFrame({"date": dates[okd], "county_code": cc, "DH": np.nanmax(DH[okd][:, m], axis=1), "DPD": (DPD[okd][:, m] * w[None]).sum(axis=1), "TMAXP": (TP[okd][:, m] * w[None]).sum(axis=1)}))
t = pd.concat(rows, ignore_index=True)
n = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}, usecols=["date", "county_code", "tmin_cold"]); n["date"] = pd.to_datetime(n.date)
clim = pd.read_csv(HERE / "county_design_temperature.csv", dtype={"county_code": str}).set_index("county_code").p05; n["F"] = np.maximum(n.county_code.map(clim) - n.tmin_cold, 0)
n = n.merge(t, on=["date", "county_code"], how="left")
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); cs = list(z["counties"]); gust = pd.DataFrame(np.nan_to_num(z["values"][..., 0]), index=dz, columns=cs); gust.index.name = "date"
n = n.merge(gust.stack().rename("GUST").reset_index().rename(columns={"level_1": "county_code"}), on=["date", "county_code"], how="left"); n["loss_ym"] = n.date.dt.strftime("%Y-%m")
def at_peak(d):
    i = d.F.idxmax(); return pd.Series({"F": d.F.max(), "DH": d.loc[i, "DH"], "DPD": d.loc[i, "DPD"], "TMAXP": d.loc[i, "TMAXP"], "GUST": d.loc[i, "GUST"], "DH_sum": d.DH.sum()})
mon = n.groupby(["county_code", "loss_ym"]).apply(at_peak).reset_index()
print("nightly corr among exposed nights (F>0): F~DH %.2f, F~DPD %.2f, F~TMAXP %.2f, F~GUST %.2f, DPD~TMAXP %.2f" % tuple(spearmanr(n[n.F > 0][a], n[n.F > 0][b], nan_policy="omit")[0] for a, b in (("F", "DH"), ("F", "DPD"), ("F", "TMAXP"), ("F", "GUST"), ("DPD", "TMAXP"))))
cg = pd.read_csv(HERE / "rma_freeze_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); cg = cg.merge(mon, on=["county_code", "loss_ym"], how="left")
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
w = cg[cg.month.isin([11, 12, 1, 2, 3])].copy(); w["F"] = w.F.fillna(0); w["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]; w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True)
ex = (w.F > 0).values
zz = lambda x: ((x - np.nanmean(x[ex])) / np.nanstd(x[ex])).fillna(0)
w["z_DH"] = zz(np.log1p(w.DH)); w["z_DPD"] = zz(w.DPD); w["z_TMAXP"] = zz(w.TMAXP); w["z_GUST"] = zz(np.log1p(w.GUST)); w["z_DHsum"] = zz(np.log1p(w.DH_sum))
def S_of(x, df, mods): th, gamma = np.exp(x[:8]), np.exp(x[8]); mult = np.exp(sum(x[9 + j] * df[m].values for j, m in enumerate(mods))) if mods else 1.0; return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * df.F.values ** 2 * mult)
def loss(x, df, mods): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, mods)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, mods, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.004)), np.log(3.0), np.zeros(len(mods))] if x0 is None else x0, args=(df, mods), method="L-BFGS-B").x
def loyo(df, mods):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], mods), df[te], mods)
    return pred
def metrics(pred):
    r = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d_f[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d_f[ex] * w.liability[ex]).sum()), 3)}
    for g in ("citrus", "vegetable", "other_fruit"):
        m = ex & (w.group == g).values; r[g] = round(float(spearmanr(pred[m], w.d_f[m])[0]), 3)
    return r
out = {"base": metrics(loyo(w, []))}; print("base", out["base"])
rng = np.random.default_rng(0); EXPECT = {"z_DH": "+", "z_DHsum": "+", "z_TMAXP": "-", "z_DPD": "-", "z_GUST": "+"}
for mod in EXPECT:
    xf = fit(w, [mod]); obs = float(xf[9]); null = []
    for _ in range(200):
        a = w.copy(); a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values)); null.append(float(fit(a, [mod], x0=xf)[9]))
    out[mod] = {"coef": round(obs, 3), "perm_p95_abs": round(float(np.quantile(np.abs(null), 0.95)), 3), "p": float((np.abs(null) >= abs(obs)).mean()), "expected_sign": EXPECT[mod], "sign_ok": (obs > 0) == (EXPECT[mod] == "+"), "loyo": metrics(loyo(w, [mod]))}; print(mod, out[mod])
keep = [m for m in EXPECT if out[m]["p"] <= 0.05 and out[m]["sign_ok"]]
if keep:
    xj = fit(w, keep); out["joint"] = {"mods": keep, "coefs": {m: round(float(xj[9 + j]), 3) for j, m in enumerate(keep)}, "loyo": metrics(loyo(w, keep))}; print("joint", out["joint"])
json.dump(out, open(HERE / "perm200_test_v4_type.json", "w"), indent=1, default=float); print("DONE")
