"""Fairness check: in all months, control peak wind with its dose bins (the U1 threshold shape) instead of a single log-linear term; does duration still add?"""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
dur = pd.read_csv(HERE / "county_month_wind_duration.csv", dtype={"county_code": str}); dur["county_code"] = dur.county_code.str.zfill(3)
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(dur[["county_code", "loss_ym", "hrs18_p90", "hrs25_p90"]], on=["county_code", "loss_ym"], how="left").fillna({"hrs18_p90": 0, "hrs25_p90": 0})
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
p["z_r"], p["z_r_sum"], p["z_h18"], p["z_h25"] = zl(p.r), zl(p.r_sum), zl(p.hrs18_p90), zl(p.hrs25_p90); p["cl"] = p.year.astype(str)
bins = [-0.001, 10, 18, 25, 33, 42, 1e9]; dd = pd.get_dummies(pd.cut(p.w, bins, labels=["w0_10", "w10_18", "w18_25", "w25_33", "w33_42", "w42p"]), dtype=float).drop(columns="w0_10"); p = pd.concat([p, dd], axis=1)
ctrl = list(dd.columns) + ["z_r", "z_r_sum"]
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); a[target] = a.groupby("county_code")[target].transform(lambda x: rng.permutation(x.values)); null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
out = {"base_bins": f(fe_reg(p, "d_w", ctrl, True))}; print("wind bins only:", out["base_bins"])
for feat in ("z_h18", "z_h25"):
    r = fe_reg(p, "d_w", ctrl + [feat], True); pm = perm(p, "d_w", ctrl + [feat], feat); out[feat] = {"coef": f(r)[feat], "bins": {k: v for k, v in f(r).items() if k.startswith("w")}, "perm": pm}
    print(feat, f(r)[feat], pm, "| bins:", {k: v.split(" ")[0] for k, v in f(r).items() if k.startswith("w")})
json.dump(out, open(HERE / "duration_test_nonlinear.json", "w"), indent=1); print("DONE")
