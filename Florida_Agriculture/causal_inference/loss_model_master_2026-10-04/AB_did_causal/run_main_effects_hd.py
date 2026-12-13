"""Do ponding (h) and 7-day wet hours (d) have main effects on d_w beyond rain and wind? TWFE, FL panel, permutation within county."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
exec(open(HERE / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "year", "liability", "d_obs", "w_h_p90", "r_max", "r_sum", "h_max", "d_hours"])
agg = u.groupby(["county_code", "group", "loss_ym", "year"]).apply(lambda g: pd.Series({
    "liability": g.liability.sum(), "d_w": np.average(g.d_obs, weights=g.liability) if g.liability.sum() > 0 else np.nan,
    "w": g.w_h_p90.iloc[0], "r": g.r_max.iloc[0], "rs": g.r_sum.iloc[0], "h": g.h_max.iloc[0], "dh": g.d_hours.iloc[0]})).reset_index()
agg["unit"] = agg.county_code.astype(str) + "_" + agg.group; agg["time"] = agg.loss_ym; agg["cl"] = agg.year.astype(str)
z = lambda x: (np.log1p(x) - np.log1p(x).mean()) / np.log1p(x).std()
for c in ("w", "r", "rs", "h", "dh"): agg["z" + c] = z(agg[c])
agg["T"] = (agg.w >= 25).astype(float)
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
out = {}
def perm(df, y, xs, target, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); a[target] = a.groupby("county_code")[target].transform(lambda x: rng.permutation(x.values)); null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
samples = {"all": agg, "nonstorm_T0": agg[agg["T"] == 0], "storm_T1": agg[agg["T"] == 1]}
for name, df in samples.items():
    base = ["zw", "zr", "zrs"] if name != "storm_T1" else ["zw", "zr", "zrs"]
    r1 = fe_reg(df, "d_w", base, True); r2 = fe_reg(df, "d_w", base + ["zh"], True); r3 = fe_reg(df, "d_w", base + ["zdh"], True); r4 = fe_reg(df, "d_w", base + ["zh", "zdh"], True)
    out[name] = {"n": r1["n"], "clusters": r1["clusters"], "base": f(r1), "plus_h": f(r2), "plus_d": f(r3), "plus_hd": f(r4),
                 "perm_h_given_wind_rain": perm(df, "d_w", base + ["zh"], "zh"), "perm_d_given_wind_rain": perm(df, "d_w", base + ["zdh"], "zdh")}
    print(name, "n", r1["n"], "\n  base", f(r1), "\n  +h", f(r2), "\n  +d", f(r3), "\n  +hd", f(r4), "\n  perm h", out[name]["perm_h_given_wind_rain"], "\n  perm d", out[name]["perm_d_given_wind_rain"])
# h/d alone without rain (is their raw signal real?)
for name, df in samples.items():
    out[name]["h_alone"] = f(fe_reg(df, "d_w", ["zw", "zh"], True)); out[name]["d_alone"] = f(fe_reg(df, "d_w", ["zw", "zdh"], True))
    out[name]["perm_h_given_wind_only"] = perm(df, "d_w", ["zw", "zh"], "zh", seed=3)
    print(name, "h alone", out[name]["h_alone"], "perm", out[name]["perm_h_given_wind_only"], "| d alone", out[name]["d_alone"])
json.dump(out, open(HERE / "main_effects_hd.json", "w"), indent=1); print("DONE")
