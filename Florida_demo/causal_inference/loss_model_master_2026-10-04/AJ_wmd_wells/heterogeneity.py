import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"; AD = M / "AD_usgs_wells"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
cm = pd.read_csv(HERE / "county_month_well_anomaly_combined.csv", dtype={"county_code": str}); cm["county_code"] = cm.county_code.str.zfill(3)
src_by_county = cm.groupby("county_code").src.agg(lambda s: "+".join(sorted(set("+".join(s).split("+")))))
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(cm.rename(columns={"ym": "loss_ym"}), on=["county_code", "loss_ym"], how="inner")
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
p["z_w"], p["z_r"], p["z_wt"] = zl(p.w), zl(p.r), zz(p.wt_z); p["cl"] = p.year.astype(str); p["Txzw"], p["Txzr"], p["Txwt"] = p["T"] * p.z_w, p["T"] * p.z_r, p["T"] * p.z_wt
p["county_src"] = p.county_code.map(src_by_county)
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, src, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); a[src] = a.groupby("county_code")[src].transform(lambda x: rng.permutation(x.values)); a[target] = a["T"] * a[src]; null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
xs = ["T", "z_w", "z_r", "z_wt", "Txzw", "Txzr", "Txwt"]; out = {}
subsets = {"USGS_only_counties": p[p.county_src == "USGS"], "SWFWMD_only_counties": p[p.county_src == "SWFWMD"], "both_source_counties": p[p.county_src == "SWFWMD+USGS"], "all": p}
for name, df in subsets.items():
    if df["T"].sum() < 15: print(name, "too few treated", int(df["T"].sum())); continue
    r = fe_reg(df, "d_w", xs, True); pm = perm(df, "d_w", xs, "Txwt", "z_wt", seed=2)
    out[name] = {"n": r["n"], "counties": int(df.county_code.nunique()), "treated": int(df["T"].sum()), "T_x_wt": f(r)["Txwt"], "perm": pm}; print(name, out[name])
# validity of SWFWMD anomaly: rain -> water-table response, as in AG §1
z = np.load("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02/daily_factors.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); P = np.nan_to_num(z["values"][..., 1])
rain = pd.DataFrame(P, index=dates, columns=cs).resample("MS").sum(); rain.index = rain.index.strftime("%Y-%m")
gains = {}
for c, g in cm.groupby("county_code"):
    if c not in rain.columns: continue
    x = g.set_index("ym").wt_z; r_ = rain[c].reindex(x.index); mon = pd.Series(pd.to_datetime(x.index).month, index=x.index); ra = (r_ - r_.groupby(mon).transform("mean")) / r_.groupby(mon).transform("std"); ok = (ra.notna() & x.notna()).values
    if ok.sum() >= 24: gains[c] = {"src": src_by_county[c], "rain_wt_spearman": round(float(spearmanr(ra.values[ok], x.values[ok])[0]), 2), "n": int(ok.sum())}
gd = pd.DataFrame(gains).T; print("\nrain->water-table Spearman by source:\n", gd.groupby("src").rain_wt_spearman.agg(["median", "min", "max", "count"]).to_string()); out["rain_response_by_source"] = gd.groupby("src").rain_wt_spearman.median().to_dict()
json.dump(out, open(HERE / "heterogeneity.json", "w"), indent=1, default=float); print("DONE")
