import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
exec(open(HERE / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "year", "liability", "d_obs", "w_h_p90", "r_max", "h_max"])
agg = u.groupby(["county_code", "group", "loss_ym", "year"]).apply(lambda g: pd.Series({
    "liability": g.liability.sum(), "d_w": np.average(g.d_obs, weights=g.liability) if g.liability.sum() > 0 else np.nan,
    "w": g.w_h_p90.iloc[0], "r": g.r_max.iloc[0], "h": g.h_max.iloc[0]})).reset_index()
agg["unit"] = agg.county_code.astype(str) + "_" + agg.group; agg["time"] = agg.loss_ym; agg["cl"] = agg.year.astype(str)
agg["T"] = (agg.w >= 25).astype(float)
cm = agg.drop_duplicates(["county_code", "loss_ym"]); qh = cm.h.quantile(0.9)
agg["H"] = (agg.h >= qh).astype(float); lr = np.log1p(agg.r); agg["zr"] = (lr - lr.mean()) / lr.std()
agg["TxH"] = agg["T"] * agg.H; agg["Txzr"] = agg["T"] * agg.zr
agg.to_csv(HERE / "panel_FL_county_group_month.csv.gz", index=False)
rng = np.random.default_rng(1); res = {}
for name, col in (("TxH", "H"), ("Txzr", "zr")):
    obs = fe_reg(agg, "d_w", ["T", col, name], True)[name]["beta"]; null = []
    for _ in range(200):
        a = agg.copy(); a[col] = a.groupby("county_code")[col].transform(lambda x: rng.permutation(x.values)); a[name] = a["T"] * a[col]
        null.append(fe_reg(a, "d_w", ["T", col, name], True)[name]["beta"])
    res[name] = {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
    print(name, res[name])
r = json.load(open(HERE / "interaction_results.json")); r["permutations_extra"] = res; json.dump(r, open(HERE / "interaction_results.json", "w"), indent=1); print("DONE")
