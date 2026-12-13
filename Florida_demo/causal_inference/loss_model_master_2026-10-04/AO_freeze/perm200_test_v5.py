import json, glob, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
W = np.load(HERE / "era5_county_weights.npz"); Wm = W["W"]; codes = [str(c) for c in W["county_codes"]]
n = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}, usecols=["date", "county_code", "tmin_cold"]); n["date"] = pd.to_datetime(n.date)
clim = pd.read_csv(HERE / "county_design_temperature.csv", dtype={"county_code": str}).set_index("county_code").p05; n["F"] = np.maximum(n.county_code.map(clim) - n.tmin_cold, 0)
# coldest-cell index per county-night needed for TCC/W10 at coldest cell: recompute from nightly tmin fields
rows = []
for f in sorted(glob.glob(str(HERE / "era5_t2m/*_v5.npz"))):
    yr = Path(f).name[:4]; z = np.load(f); zn = np.load(HERE / f"era5_t2m/{yr}_nightly.npz"); dates = pd.to_datetime(z["dates"]); tmin = zn["tmin"]; ok = np.isfinite(z["tcc"][:, 0, 0]) & np.isfinite(tmin[:, 0, 0])
    for ci, cc in enumerate(codes):
        m = Wm[ci] > 0; w = Wm[ci][m] / Wm[ci][m].sum(); tm = np.where(m[None], tmin[ok], np.inf).reshape(ok.sum(), -1); cold = tm.argmin(axis=1)
        flat = lambda a: a[ok].reshape(ok.sum(), -1)
        rows.append(pd.DataFrame({"date": dates[ok], "county_code": cc, "TCC": np.take_along_axis(flat(z["tcc"]), cold[:, None], 1)[:, 0], "W10N": np.take_along_axis(flat(z["w10"]), cold[:, None], 1)[:, 0],
                                  "SOIL": (z["swvl1"][ok][:, m] * w[None]).sum(axis=1), "WARM14": (z["warm14"][ok][:, m] * w[None]).sum(axis=1), "CHILL30": (z["chill30"][ok][:, m] * w[None]).sum(axis=1)}))
t = pd.concat(rows, ignore_index=True); n = n.merge(t, on=["date", "county_code"], how="left")
px = pd.read_csv(M / "AE_bucket_proxy/county_month_bucket_proxy.csv", dtype={"county_code": str}); px["county_code"] = px.county_code.str.zfill(3); n["loss_ym"] = n.date.dt.strftime("%Y-%m"); n = n.merge(px.rename(columns={"wt_proxy_z": "WTPX"}), on=["county_code", "loss_ym"], how="left")
# county winter climatology anomalies for WARM14 and SOIL
win = n.date.dt.month.isin([11, 12, 1, 2, 3]); cl = n[win].groupby("county_code")[["WARM14", "SOIL"]].agg(["mean", "std"])
n["WARM14_a"] = (n.WARM14 - n.county_code.map(cl[("WARM14", "mean")])) / n.county_code.map(cl[("WARM14", "std")]); n["SOIL_a"] = (n.SOIL - n.county_code.map(cl[("SOIL", "mean")])) / n.county_code.map(cl[("SOIL", "std")])
def at_peak(d):
    i = d.F.idxmax(); r = d.loc[i]; return pd.Series({"F": r.F, "TCC": r.TCC, "W10N": r.W10N, "SOIL_a": r.SOIL_a, "WARM14_a": r.WARM14_a, "CHILL30": r.CHILL30, "WTPX": r.WTPX})
mon = n.groupby(["county_code", "loss_ym"]).apply(at_peak).reset_index()
cg = pd.read_csv(HERE / "rma_freeze_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); cg = cg.merge(mon, on=["county_code", "loss_ym"], how="left")
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
w = cg[cg.month.isin([11, 12, 1, 2, 3])].copy(); w["F"] = w.F.fillna(0); w["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]; w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True)
ex = (w.F > 0).values; zz = lambda x: ((x - np.nanmean(x[ex])) / np.nanstd(x[ex])).fillna(0)
for c in ("TCC", "W10N", "SOIL_a", "WARM14_a", "CHILL30", "WTPX"): w["z_" + c] = zz(w[c])
print("exposed-night corr with F:", {c: round(float(spearmanr(w[ex].F, w[ex][c], nan_policy="omit")[0]), 2) for c in ("TCC", "W10N", "SOIL_a", "WARM14_a", "CHILL30", "WTPX")})
def S_of(x, df, mods): th, gamma = np.exp(x[:8]), np.exp(x[8]); mult = np.exp(sum(x[9 + j] * df[m].values for j, m in enumerate(mods))) if mods else 1.0; return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * df.F.values ** 2 * mult)
def loss(x, df, mods): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, mods)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, mods, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.004)), np.log(3.0), np.zeros(len(mods))] if x0 is None else x0, args=(df, mods), method="L-BFGS-B").x
def loyo(df, mods):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = (df.year != yr).values, (df.year == yr).values; pred[te] = S_of(fit(df[tr], mods), df[te], mods)
    return pred
def metrics(pred, e=ex):
    r = {"spearman_exposed": round(float(spearmanr(pred[e], w.d_f[e])[0]), 3), "ratio": round(float((pred[e] * w.liability[e]).sum() / (w.d_f[e] * w.liability[e]).sum()), 3)}
    for g in ("citrus", "vegetable", "other_fruit"):
        m = e & (w.group == g).values; r[g] = round(float(spearmanr(pred[m], w.d_f[m])[0]), 3)
    return r
out = {"base": metrics(loyo(w, []))}; print("base", out["base"])
rng = np.random.default_rng(0); EXPECT = {"z_TCC": "-", "z_W10N": "+", "z_WARM14_a": "+", "z_CHILL30": "-", "z_SOIL_a": "-", "z_WTPX": "-"}
def perm_test(df, mod, n=200):
    xf = fit(df, [mod]); obs = float(xf[9]); null = []
    for _ in range(n):
        a = df.copy(); a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values)); null.append(float(fit(a, [mod], x0=xf)[9]))
    return obs, float(np.quantile(np.abs(null), 0.95)), float((np.abs(null) >= abs(obs)).mean())
for mod in EXPECT:
    obs, p95, p = perm_test(w, mod); out[mod] = {"coef": round(obs, 3), "perm_p95_abs": round(p95, 3), "p": p, "expected": EXPECT[mod], "sign_ok": (obs > 0) == (EXPECT[mod] == "+"), "loyo": metrics(loyo(w, [mod]))}; print(mod, out[mod])
# stratified soil test: radiative nights (clear & calm) vs advective
rad = (w.TCC < 0.3) & (w.W10N < 2.5); print("radiative share of exposed county-months:", round(float(rad[ex].mean()), 2))
for name, mask in (("radiative", rad), ("advective", ~rad)):
    sub = w[mask & (w.F > 0)].reset_index(drop=True)
    if len(sub) < 300: print(name, "too few", len(sub)); continue
    for mod in ("z_SOIL_a", "z_WTPX"):
        xf = fit(sub, [mod]); obs = float(xf[9]); null = []
        for _ in range(200):
            a = sub.copy(); a[mod] = a.groupby("county_code")[mod].transform(lambda s: rng.permutation(s.values)); null.append(float(fit(a, [mod], x0=xf)[9]))
        out[f"{mod}_{name}"] = {"n": int(len(sub)), "coef": round(obs, 3), "perm_p95_abs": round(float(np.quantile(np.abs(null), 0.95)), 3), "p": float((np.abs(null) >= abs(obs)).mean())}; print(name, mod, out[f"{mod}_{name}"])
keep = [m for m in EXPECT if out[m]["p"] <= 0.05 and out[m]["sign_ok"] and out[m]["loyo"]["spearman_exposed"] >= out["base"]["spearman_exposed"]]
if keep: xj = fit(w, keep); out["joint"] = {"mods": keep, "coefs": {m: round(float(xj[9 + j]), 3) for j, m in enumerate(keep)}, "loyo": metrics(loyo(w, keep))}; print("joint", out["joint"])
json.dump(out, open(HERE / "perm200_test_v5.json", "w"), indent=1, default=float); print("DONE")
