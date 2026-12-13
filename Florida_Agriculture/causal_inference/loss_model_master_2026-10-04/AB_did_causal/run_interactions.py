"""Effect modification in the FL DiD (pre-specified): does the wind treatment effect change with rain or ponding?
T = 1[w_h_p90 >= 25]; R = 1[county-month r_max >= its 2004-2024 90th percentile]; H = 1[h_max >= 90th pct].
Outcome d_w (weather union), TWFE county x group + month, cluster by year (21). Also continuous: T x z(log1p r_max).
"""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
exec(open(HERE / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])  # defines demean, fe_reg
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "year", "liability", "d_obs", "w_h_p90", "r_max", "h_max", "d_hours"])
agg = u.groupby(["county_code", "group", "loss_ym", "year"]).apply(lambda g: pd.Series({
    "liability": g.liability.sum(), "d_w": np.average(g.d_obs, weights=g.liability) if g.liability.sum() > 0 else np.nan,
    "w": g.w_h_p90.iloc[0], "r": g.r_max.iloc[0], "h": g.h_max.iloc[0], "dh": g.d_hours.iloc[0]})).reset_index()
agg["unit"] = agg.county_code.astype(str) + "_" + agg.group; agg["time"] = agg.loss_ym; agg["cl"] = agg.year.astype(str)
agg["T"] = (agg.w >= 25).astype(float)
cm = agg.drop_duplicates(["county_code", "loss_ym"])
qr, qh, qd = cm.r.quantile(0.9), cm.h.quantile(0.9), cm.dh.quantile(0.9)
agg["R"] = (agg.r >= qr).astype(float); agg["H"] = (agg.h >= qh).astype(float); agg["Dd"] = (agg.dh >= qd).astype(float)
agg["TxR"] = agg["T"] * agg.R; agg["TxH"] = agg["T"] * agg.H; agg["TxD"] = agg["T"] * agg.Dd
zr = (np.log1p(agg.r) - np.log1p(agg.r).mean()) / np.log1p(agg.r).std(); agg["Txzr"] = agg["T"] * zr; agg["zr"] = zr
out = {"thresholds": {"r_max_p90_mm": float(qr), "h_max_p90": float(qh), "d_hours_p90": float(qd)},
       "treated_with_R": int((agg["T"] * agg.R).sum()), "treated_without_R": int((agg["T"] * (1 - agg.R)).sum()),
       "treated_with_H": int((agg["T"] * agg.H).sum())}
out["T_R_TxR"] = fe_reg(agg, "d_w", ["T", "R", "TxR"], True)
out["T_H_TxH"] = fe_reg(agg, "d_w", ["T", "H", "TxH"], True)
out["T_D_TxD"] = fe_reg(agg, "d_w", ["T", "Dd", "TxD"], True)
out["T_zr_Txzr"] = fe_reg(agg, "d_w", ["T", "zr", "Txzr"], True)
out["all"] = fe_reg(agg, "d_w", ["T", "R", "H", "TxR", "TxH"], True)
# permutation null for TxR: shuffle R within county (keeps T fixed), 200 draws
rng = np.random.default_rng(0); null = []
for _ in range(200):
    a = agg.copy(); a["R"] = a.groupby("county_code").R.transform(lambda x: rng.permutation(x.values)); a["TxR"] = a["T"] * a.R
    null.append(fe_reg(a, "d_w", ["T", "R", "TxR"], True)["TxR"]["beta"])
b = out["T_R_TxR"]["TxR"]["beta"]; out["TxR_permutation"] = {"obs": b, "null_p95": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(b)).mean())}
json.dump(out, open(HERE / "interaction_results.json", "w"), indent=1)
for k in ("T_R_TxR", "T_H_TxH", "T_D_TxD", "T_zr_Txzr", "all"):
    print(k, {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in out[k].items() if isinstance(v, dict)})
print("TxR perm", out["TxR_permutation"]); print(out["thresholds"], {k: out[k] for k in ("treated_with_R", "treated_without_R", "treated_with_H")}); print("DONE")
