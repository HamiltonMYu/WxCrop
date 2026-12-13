"""Monthly water-table features + AB §7 design test (policy.json)."""
import json, glob, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
# county_idx -> county_code mapping, from S item's monthly file ordering (county_idx 1..67 -> sorted FL county codes)
S = pd.read_csv(M / "S_parcel_flood_feature/county_month_parcel_flood.csv", dtype={"county_code": str})
codes = sorted(S.county_code.unique()); assert len(codes) == 67
d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(HERE / "daily/*.csv.gz")))], ignore_index=True)
d["county_code"] = d.county_idx.map(lambda i: codes[i - 1]); d["loss_ym"] = d.date.str[:7]
d = d[d.coverage >= 0.9]
def runlen(x):
    best = cur = 0
    for v in x: cur = cur + 1 if v else 0; best = max(best, cur)
    return best
m = d.sort_values("date").groupby(["county_code", "loss_ym"]).agg(
    wt_sat0_max=("ag_frac_sat0", "max"), wt_le01_max=("ag_frac_le01", "max"), wt_le04_max=("ag_frac_le04", "max"),
    wt_le01_mean=("ag_frac_le01", "mean"), wt_days_le01=("ag_frac_le01", lambda x: int((x >= 0.10).sum())),
    wt_hours_le01_sum=("ag_hours_le01", "sum"), wt_hours_le01_run=("ag_frac_le01", lambda x: runlen(x.values >= 0.10)),
    all_le01_max=("all_frac_le01", "max"), days=("date", "size")).reset_index()
m.to_csv(HERE / "county_month_water_table.csv", index=False); print("monthly rows", len(m), m.loss_ym.min(), m.loss_ym.max())
print(m[["wt_sat0_max", "wt_le01_max", "wt_le04_max", "wt_days_le01", "wt_hours_le01_sum", "wt_hours_le01_run"]].describe().round(3).to_string())
# ---- panel
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(m, on=["county_code", "loss_ym"], how="inner")
z = lambda x: (np.log1p(x) - np.log1p(x).mean()) / np.log1p(x).std()
for c in ("w", "r", "r_sum", "h", "wt_sat0_max", "wt_le01_max", "wt_le04_max", "wt_days_le01", "wt_hours_le01_sum", "wt_hours_le01_run"): p["z_" + c] = z(p[c].fillna(0))
p["cl"] = p.year.astype(str); print("panel rows", len(p), "treated", int(p["T"].sum()))
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); a[target] = a.groupby("county_code")[target].transform(lambda x: rng.permutation(x.values)); null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
base = ["z_w", "z_r", "z_r_sum"]; out = {}
for name, df in {"all": p, "nonstorm_T0": p[p["T"] == 0], "storm_T1": p[p["T"] == 1]}.items():
    out[name] = {"n": int(len(df)), "base": f(fe_reg(df, "d_w", base, True))}
    for feat in ("z_wt_sat0_max", "z_wt_le01_max", "z_wt_le04_max", "z_wt_days_le01", "z_wt_hours_le01_sum", "z_wt_hours_le01_run"):
        r = fe_reg(df, "d_w", base + [feat], True); pm = perm(df, "d_w", base + [feat], feat)
        out[name][feat] = {"coef": f(r)[feat], "perm": pm}; print(name, feat, f(r)[feat], pm)
    r = fe_reg(df, "d_w", base + ["z_h", "z_wt_le01_max"], True); out[name]["h_vs_wt_le01"] = f(r); print(name, "h vs wt", f(r))
# ---- direct check on the 15 flagged non-storm county-months
flag = [("081", "2012-04"), ("021", "2011-09"), ("063", "2015-10")]
try:
    import re; txt = open(M / "S_parcel_flood_feature/README.md").read()
    names = re.findall(r"([A-Z][A-Za-z .]+?) (20\d\d-\d\d) \$", txt)
except Exception: names = []
clim = m.groupby("county_code").agg(le01_p50=("wt_le01_max", "median"), le01_p90=("wt_le01_max", lambda x: x.quantile(0.9)), hrs_p50=("wt_hours_le01_sum", "median"), hrs_p90=("wt_hours_le01_sum", lambda x: x.quantile(0.9)))
top = p[p["T"] == 0].sort_values("d_w", ascending=False)
top = top.groupby(["county_code", "loss_ym"]).agg(d_w=("d_w", "max"), liability=("liability", "sum"), wt_le01_max=("wt_le01_max", "first"), wt_hours=("wt_hours_le01_sum", "first"), r=("r", "first")).reset_index()
top["loss_usd"] = top.d_w * top.liability; top = top.sort_values("loss_usd", ascending=False).head(15).merge(clim, on="county_code")
top["le01_above_p90"] = top.wt_le01_max > top.le01_p90; top["hrs_above_p90"] = top.wt_hours > top.hrs_p90
print("\nTop-15 non-storm county-months by d_w x liability:\n", top[["county_code", "loss_ym", "loss_usd", "r", "wt_le01_max", "le01_p50", "le01_p90", "wt_hours", "hrs_p90", "le01_above_p90", "hrs_above_p90"]].round(3).to_string())
out["top15_nonstorm"] = {"n_le01_above_county_p90": int(top.le01_above_p90.sum()), "n_hours_above_county_p90": int(top.hrs_above_p90.sum()), "rows": top.to_dict("records")}
json.dump(out, open(HERE / "water_table_test.json", "w"), indent=1, default=float); print("DONE")
