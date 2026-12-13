import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"; FA = Path("/path/to/WxCrop/Florida_Agriculture")
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
age = json.load(open(FA / "crop_age.json")); est = {k: v.get("est") for k, v in age.items() if isinstance(v, dict) and v.get("est") is not None}
par = pd.read_csv(M / "A_county_citrus_anchor/fsaid13_citrus_parcel_baseline_county_conserving_2023_24.csv.gz"); par["est_age_2025"] = par.ALG_ID.map(est)
names = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", usecols=["county_code", "county"], dtype={"county_code": str}).drop_duplicates(); names["county_code"] = names.county_code.str.zfill(3)
nm = {c.lower().replace(" ", "").replace(".", ""): k for c, k in zip(names.county, names.county_code)}; par["county_code"] = par.COUNTY.str.lower().str.replace(" ", "").str.replace(".", "").map(nm)
par = par.dropna(subset=["county_code", "est_age_2025"]); print("citrus parcels with age:", len(par), "of", len(pd.read_csv(M / "A_county_citrus_anchor/fsaid13_citrus_parcel_baseline_county_conserving_2023_24.csv.gz")), "counties", par.county_code.nunique())
def county_age(y):
    a = (par.est_age_2025 - (2025 - y)).clip(lower=0); w = par.ACRES
    g = pd.DataFrame({"county_code": par.county_code, "age": a, "w": w, "young": (a <= 8).astype(float), "old": (a >= 30).astype(float)})
    return g.groupby("county_code").apply(lambda d: pd.Series({"age_mean": np.average(d.age, weights=d.w), "share_young": np.average(d.young, weights=d.w), "share_old": np.average(d.old, weights=d.w), "acres": d.w.sum()})).reset_index().assign(year=y)
A = pd.concat([county_age(y) for y in range(2004, 2025)], ignore_index=True); A.to_csv(HERE / "county_citrus_age_by_year.csv", index=False)
print(A[A.year == 2017].sort_values("acres", ascending=False).head(8).round(2).to_string())
out = {"n_parcels_with_age": int(len(par))}
# ---- (1) TAP
T = pd.read_csv(M / "H_tap_tree_asset/tap_county_year_vs_dose.csv", dtype={"county_code": str}); T["county_code"] = T.county_code.str.zfill(3); T["year"] = T.py.astype(int) - 1
T = T.merge(A, on=["county_code", "year"], how="inner"); print("TAP rows with citrus age:", len(T))
import statsmodels.api as sm
X = pd.DataFrame({"dose": T.dose, "dose_x_age": T.dose * (T.age_mean - T.age_mean.mean()), "dose_x_old": T.dose * (T.share_old - T.share_old.mean()), "dose_x_young": T.dose * (T.share_young - T.share_young.mean())}); X = sm.add_constant(X)
mod = sm.OLS(np.log1p(T.excess.clip(lower=0)), X).fit(cov_type="cluster", cov_kwds={"groups": T.py}); out["tap_ols_log_excess"] = {k: (round(float(mod.params[k]), 4), round(float(mod.pvalues[k]), 3)) for k in X.columns}; print("TAP:", out["tap_ols_log_excess"])
hi = T[T.dose >= 25]; out["tap_storm_rows_spearman"] = {"excess_vs_age": round(float(spearmanr(hi.excess, hi.age_mean)[0]), 3), "excess_vs_share_old": round(float(spearmanr(hi.excess, hi.share_old)[0]), 3), "n": int(len(hi))}; print(out["tap_storm_rows_spearman"])
# ---- (2) RMA citrus DiD
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3); p = p[p.group == "citrus"]
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(A, on=["county_code", "year"], how="inner")
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
p["z_r"], p["z_rs"] = zl(p.r), zl(p.r_sum.fillna(0)); p["cl"] = p.year.astype(str)
for t in (18, 25, 33): p[f"relu{t}"] = np.maximum(p.w - t, 0)
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm_static(df, y, xs, target, static, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    cmap = df.drop_duplicates("county_code").set_index("county_code")[static]
    for _ in range(n):
        a = df.copy(); a[static] = a.county_code.map(pd.Series(rng.permutation(cmap.values), index=cmap.index)); a[target] = a["T"] * a[static]; null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
print("citrus panel rows", len(p), "counties", p.county_code.nunique(), "treated", int(p["T"].sum()))
for static in ("age_mean", "share_old", "share_young"):
    p[static + "_z"] = zz(p[static]); p["ix"] = p["T"] * p[static + "_z"]; xs = ["relu18", "relu25", "relu33", "z_r", "z_rs", "T", "ix"]
    r = fe_reg(p, "d_w", xs, True); pm = perm_static(p, "d_w", xs, "ix", static + "_z", seed=1); out[f"rma_citrus_T_x_{static}"] = {"coef": f(r)["ix"], "T": f(r)["T"], "perm": pm}; print(f"RMA citrus T x {static}:", f(r)["ix"], pm)
json.dump(out, open(HERE / "results.json", "w"), indent=1, default=float); print("DONE")
