"""Post-hoc (flagged): the T x water-table interaction mechanism is pre-storm saturation. Test T x ANTECEDENT state = previous month's value (proxy and measured), instead of same-month max which in storm months is the storm's own rain."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"; AD = M / "AD_usgs_wells"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
feat = pd.read_csv(HERE / "county_month_bucket_proxy.csv", dtype={"county_code": str}); feat["county_code"] = feat.county_code.str.zfill(3)
feat = feat.sort_values(["county_code", "loss_ym"]); feat["px_prev"] = feat.groupby("county_code").wt_proxy_z.shift(1)
wells = pd.read_csv(AD / "county_month_well_anomaly.csv", dtype={"county_cd": str}).rename(columns={"county_cd": "county_code", "ym": "loss_ym"}); wells["county_code"] = wells.county_code.str.zfill(3)
wells = wells.sort_values(["county_code", "loss_ym"]); wells["wt_prev"] = wells.groupby("county_code").wt_z.shift(1)
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(feat, on=["county_code", "loss_ym"], how="left")
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
p["z_w"], p["z_r"], p["z_rs"] = zl(p.w), zl(p.r), zl(p.r_sum.fillna(0)); p["z_pxp"] = zz(p.px_prev.fillna(0)); p["cl"] = p.year.astype(str)
p["Txzw"], p["Txzr"], p["Txpxp"] = p["T"] * p.z_w, p["T"] * p.z_r, p["T"] * p.z_pxp
pw = p.merge(wells, on=["county_code", "loss_ym"], how="inner").dropna(subset=["wt_prev"]); pw["z_wtp"] = zz(pw.wt_prev); pw["Txwtp"] = pw["T"] * pw.z_wtp
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, src, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); a[src] = a.groupby("county_code")[src].transform(lambda x: rng.permutation(x.values)); a[target] = a["T"] * a[src]; null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
out = {}
for name, df, feat_, inter in (("well_counties_measured_prev", pw, "z_wtp", "Txwtp"), ("well_counties_proxy_prev", pw, "z_pxp", "Txpxp"), ("all_FL_proxy_prev", p, "z_pxp", "Txpxp")):
    xs = ["T", "z_w", "z_r", feat_, "Txzw", "Txzr", inter]; r = fe_reg(df, "d_w", xs, True); pm = perm(df, "d_w", xs, inter, feat_, seed=3)
    out[name] = {"main": f(r)[feat_], "interaction": f(r)[inter], "interaction_perm": pm, "n": r["n"]}; print(name, "n", r["n"], "main", f(r)[feat_], "| T x prev", f(r)[inter], pm)
print("Spearman(proxy_prev, measured_prev):", round(float(spearmanr(pw.z_pxp, pw.z_wtp)[0]), 3))
json.dump(out, open(HERE / "antecedent_results.json", "w"), indent=1); print("DONE")
