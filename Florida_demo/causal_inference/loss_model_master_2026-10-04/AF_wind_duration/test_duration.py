import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
dur = pd.read_csv(HERE / "county_month_wind_duration.csv", dtype={"county_code": str}); dur["county_code"] = dur.county_code.str.zfill(3)
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(dur[["county_code", "loss_ym", "hrs18_p90", "hrs25_p90", "hrs33_p90", "hrs18_agw"]], on=["county_code", "loss_ym"], how="left").fillna({"hrs18_p90": 0, "hrs25_p90": 0, "hrs33_p90": 0, "hrs18_agw": 0})
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
for c in ("w", "r", "r_sum", "hrs18_p90", "hrs25_p90", "hrs33_p90", "hrs18_agw"): p["z_" + c] = zl(p[c])
p["cl"] = p.year.astype(str); p["Txzw"] = p["T"] * p.z_w; p["Txzr"] = p["T"] * p.z_r
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, src=None, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); col = src or target; a[col] = a.groupby("county_code")[col].transform(lambda x: rng.permutation(x.values))
        if src: a[target] = a["T"] * a[src]
        null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
base = ["z_w", "z_r", "z_r_sum"]; out = {}
for name, df in {"all": p, "storm_T1": p[p["T"] == 1], "wind_ge18": p[p.w >= 18]}.items():
    out[name] = {"n": int(len(df)), "base": f(fe_reg(df, "d_w", base, True))}
    for feat in ("z_hrs18_p90", "z_hrs25_p90", "z_hrs33_p90", "z_hrs18_agw"):
        r = fe_reg(df, "d_w", base + [feat], True); pm = perm(df, "d_w", base + [feat], feat); out[name][feat] = {"coef": f(r)[feat], "w_coef": f(r)["z_w"], "perm": pm}
        print(name, feat, f(r)[feat], "| peak wind", f(r)["z_w"], pm)
p["Txd"] = p["T"] * p.z_hrs18_p90; r = fe_reg(p, "d_w", ["T", "z_w", "z_r", "z_hrs18_p90", "Txzw", "Txzr", "Txd"], True); pm = perm(p, "d_w", ["T", "z_w", "z_r", "z_hrs18_p90", "Txzw", "Txzr", "Txd"], "Txd", "z_hrs18_p90", seed=1)
out["T_x_hrs18"] = {"coef": f(r), "perm": pm}; print("T x hrs18:", f(r)["Txd"], pm)
json.dump(out, open(HERE / "duration_test.json", "w"), indent=1); print("DONE")
