import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
cm = pd.read_csv(HERE / "county_month_well_anomaly.csv", dtype={"county_cd": str}); cm["county_cd"] = cm.county_cd.str.zfill(3)
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(cm.rename(columns={"county_cd": "county_code", "ym": "loss_ym"}), on=["county_code", "loss_ym"], how="inner")
z = lambda x: (x - x.mean()) / x.std(); zl = lambda x: z(np.log1p(x))
p["z_w"], p["z_r"], p["z_rs"], p["z_h"] = zl(p.w), zl(p.r), zl(p.r_sum.fillna(0)), zl(p.h); p["z_wt"] = z(p.wt_z); p["cl"] = p.year.astype(str)
p["Txwt"] = p["T"] * p.z_wt; p["Txzw"] = p["T"] * p.z_w; p["Txzr"] = p["T"] * p.z_r; p["Txh"] = p["T"] * p.z_h
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, src, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); a[src] = a.groupby("county_code")[src].transform(lambda x: rng.permutation(x.values)); a[target] = a["T"] * a[src]
        null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
out = {}
m1 = fe_reg(p, "d_w", ["T", "z_wt", "Txwt"], True); out["T_wt_Txwt"] = f(m1); out["perm_Txwt"] = perm(p, "d_w", ["T", "z_wt", "Txwt"], "Txwt", "z_wt")
m2 = fe_reg(p, "d_w", ["T", "z_w", "z_r", "z_wt", "Txzw", "Txzr", "Txwt"], True); out["full"] = f(m2); out["perm_Txwt_given_wind_rain"] = perm(p, "d_w", ["T", "z_w", "z_r", "z_wt", "Txzw", "Txzr", "Txwt"], "Txwt", "z_wt", seed=1)
m3 = fe_reg(p, "d_w", ["T", "z_w", "z_r", "z_h", "Txzw", "Txzr", "Txh"], True); out["full_with_nwm_h_instead"] = f(m3); out["perm_Txh_given_wind_rain"] = perm(p, "d_w", ["T", "z_w", "z_r", "z_h", "Txzw", "Txzr", "Txh"], "Txh", "z_h", seed=2)
for k, v in out.items(): print(k, v)
json.dump(out, open(HERE / "wells_interaction.json", "w"), indent=1); print("DONE")
