import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
cm = pd.read_csv(HERE / "county_month_well_anomaly.csv", dtype={"county_cd": str}); cm["county_cd"] = cm.county_cd.str.zfill(3)
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(cm.rename(columns={"county_cd": "county_code", "ym": "loss_ym"}), on=["county_code", "loss_ym"], how="inner")
z = lambda x: (x - x.mean()) / x.std(); zl = lambda x: z(np.log1p(x))
p["z_w"], p["z_r"], p["z_r_sum"], p["z_h"] = zl(p.w), zl(p.r), zl(p.r_sum.fillna(0)), zl(p.h); p["z_wt"] = z(p.wt_z); p["wt_hi"] = (p.wt_z >= 1.0).astype(float)
p["cl"] = p.year.astype(str); print("panel rows", len(p), "counties", p.county_code.nunique(), "treated", int(p["T"].sum()), "share of FL liability covered: %.2f" % (p.liability.sum() / pd.read_csv(AB / "panel_FL_county_group_month.csv.gz").liability.sum()))
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); a[target] = a.groupby("county_code")[target].transform(lambda x: rng.permutation(x.values)); null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
base = ["z_w", "z_r", "z_r_sum"]; out = {"panel": {"rows": int(len(p)), "counties": int(p.county_code.nunique())}}
for name, df in {"all": p, "nonstorm_T0": p[p["T"] == 0], "storm_T1": p[p["T"] == 1]}.items():
    out[name] = {"n": int(len(df)), "base": f(fe_reg(df, "d_w", base, True))}
    for feat in ("z_wt", "wt_hi"):
        r = fe_reg(df, "d_w", base + [feat], True); pm = perm(df, "d_w", base + [feat], feat); out[name][feat] = {"coef": f(r)[feat], "perm": pm}; print(name, feat, f(r)[feat], pm)
    r = fe_reg(df, "d_w", base + ["z_h", "z_wt"], True); out[name]["h_and_wt"] = f(r); print(name, "h & wt:", f(r))
    r = fe_reg(df, "d_w", ["z_w", "z_wt"], True); pm = perm(df, "d_w", ["z_w", "z_wt"], "z_wt", seed=5); out[name]["wt_no_rain_control"] = {"coef": f(r)["z_wt"], "perm": pm}; print(name, "wt without rain control:", f(r)["z_wt"], pm)
# does the measured water table respond to rain at all? (sanity on the instrument)
from scipy.stats import spearmanr
cmr = p.drop_duplicates(["county_code", "loss_ym"]); out["wt_vs_rain_spearman"] = {"r_sum": float(spearmanr(cmr.wt_z, cmr.r_sum.fillna(0))[0]), "r_max": float(spearmanr(cmr.wt_z, cmr.r)[0]), "nwm_h": float(spearmanr(cmr.wt_z, cmr.h)[0])}
print("measured water-table anomaly vs monthly rain / daily-max rain / NWM ponding Spearman:", out["wt_vs_rain_spearman"])
json.dump(out, open(HERE / "wells_test.json", "w"), indent=1); print("DONE")
