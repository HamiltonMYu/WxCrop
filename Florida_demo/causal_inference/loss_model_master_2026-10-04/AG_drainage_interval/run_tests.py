import json, re, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
# ---- soil features by county
ss = pd.read_csv(HERE / "ssurgo_fl_mapunits.csv"); ss["muacres"] = pd.to_numeric(ss.muacres, errors="coerce"); ss["wtdepannmin"] = pd.to_numeric(ss.wtdepannmin, errors="coerce")
names = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", usecols=["county_code", "county"], dtype={"county_code": str}).drop_duplicates()
names["county_code"] = names.county_code.str.zfill(3); nm = {re.sub(r"[^a-z]", "", c.lower()): k for c, k in zip(names.county, names.county_code)}
def to_code(areaname):
    base = re.sub(r"\s*(County|Area|, Florida|,)\s*", " ", areaname).strip(); key = re.sub(r"[^a-z]", "", base.lower()); return nm.get(key)
ss["county_code"] = ss.areaname.map(to_code); unm = ss[ss.county_code.isna()].areaname.unique(); print("unmapped survey areas:", list(unm))
ss = ss.dropna(subset=["county_code", "muacres"]); ss["poor"] = ss.drclassdcd.isin(["Poorly drained", "Very poorly drained"]).astype(float)
soil = ss.groupby("county_code").apply(lambda g: pd.Series({"share_poor": np.average(g.poor, weights=g.muacres), "wtdep_cm": np.average(g.wtdepannmin.fillna(g.wtdepannmin.median()), weights=g.muacres), "acres": g.muacres.sum()})).reset_index()
soil.to_csv(HERE / "county_soil_drainage.csv", index=False); print("counties with soil:", len(soil)); print(soil.describe().round(2).to_string())
# ---- panel
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
px = pd.read_csv(M / "AE_bucket_proxy/county_month_bucket_proxy.csv", dtype={"county_code": str}); px["county_code"] = px.county_code.str.zfill(3)
pr = pd.read_csv(HERE / "county_month_prior_storm.csv", dtype={"county_code": str}); pr["county_code"] = pr.county_code.str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(px, on=["county_code", "loss_ym"], how="left").merge(pr, on=["county_code", "loss_ym"], how="left").merge(soil, on="county_code", how="left")
p = p.fillna({"prior30": 0, "prior60": 0, "n_prior_season": 0, "wt_proxy_z": 0}); p = p.dropna(subset=["share_poor"])
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
p["z_r"], p["z_rs"] = zl(p.r), zl(p.r_sum.fillna(0)); p["z_px"] = zz(p.wt_proxy_z); p["z_poor"] = zz(p.share_poor); p["z_wtd"] = -zz(p.wtdep_cm)  # sign: shallower table = wetter
for t in (18, 25, 33): p[f"relu{t}"] = np.maximum(p.w - t, 0)
p["cl"] = p.year.astype(str); WIND = ["relu18", "relu25", "relu33"]
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm_static(df, y, xs, target, static, dyn, n=200, seed=0):
    """shuffle the static county attribute across counties, rebuild interaction target = static * dyn"""
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    cmap = df.drop_duplicates("county_code").set_index("county_code")[static]
    for _ in range(n):
        shuf = pd.Series(rng.permutation(cmap.values), index=cmap.index); a = df.copy(); a[static] = a.county_code.map(shuf); a[target] = a[static] * a[dyn]
        null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
def perm_within(df, y, xs, target, src, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); a[src] = a.groupby("county_code")[src].transform(lambda x: rng.permutation(x.values)); a[target] = a["T"] * a[src]; null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
out = {}
# ---- A. soil drainage interactions
for static in ("z_poor", "z_wtd"):
    for dyn, label in (("z_r", "rain"), ("z_px", "proxy"), ("T", "T")):
        p["ix"] = p[static] * p[dyn]
        xs = WIND + ["z_r", "z_rs", "z_px"] + ([] if dyn == "T" else []) + (["T"] if dyn == "T" else []) + ["ix"]
        xs = list(dict.fromkeys(xs))
        for name, df in (("all", p), ("nonstorm", p[p["T"] == 0])) if dyn != "T" else (("all", p),):
            r = fe_reg(df, "d_w", xs, True); pm = perm_static(df, "d_w", xs, "ix", static, dyn, seed=1)
            out[f"{static}_x_{label}_{name}"] = {"coef": f(r)["ix"], "perm": pm, "dyn_main": f(r).get(dyn)}; print(f"{static} x {label} [{name}]", f(r)["ix"], pm)
# ---- B. prior storm interval (treated county-months only carry the flag)
for flag in ("prior30", "prior60", "n_prior_season"):
    p["Txf"] = p["T"] * p[flag]; xs = WIND + ["z_r", "z_rs", "T", "Txf"]
    r = fe_reg(p, "d_w", xs, True); pm = perm_within(p, "d_w", xs, "Txf", flag, seed=2)
    out[f"T_x_{flag}"] = {"coef": f(r)["Txf"], "T": f(r)["T"], "perm": pm, "n_treated_with_flag": int((p["T"] * (p[flag] > 0)).sum())}; print(f"T x {flag}", f(r)["Txf"], pm, "treated with flag:", int((p["T"] * (p[flag] > 0)).sum()))
json.dump(out, open(HERE / "results.json", "w"), indent=1); print("DONE")
