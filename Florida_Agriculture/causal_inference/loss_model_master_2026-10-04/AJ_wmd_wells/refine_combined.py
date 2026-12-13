"""Refinement (flagged post-hoc): (a) combine USGS and SWFWMD county-month anomalies with equal source weight instead of site count; (b) exclude SWFWMD stations whose names indicate wellfield / pumping monitoring. Report main effect and T x water table; subsets by county."""
import glob, json, re, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"; AD = M / "AD_usgs_wells"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
st = pd.read_csv(HERE / "swfwmd/stations_gw_lastrecord_joined.csv").drop_duplicates("STATION_NO")
names = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", usecols=["county_code", "county"], dtype={"county_code": str}).drop_duplicates(); names["county_code"] = names.county_code.str.zfill(3)
nm = {c.lower().replace(" ", "").replace(".", ""): k for c, k in zip(names.county, names.county_code)}
fl = json.load(open("/path/to/WxCrop/web/data/fl_counties.geojson"))["features"]; nm.update({f["properties"]["NAME"].lower().replace(" ", "").replace(".", ""): f["properties"]["COUNTY"] for f in fl})
st["county_code"] = st.COUNTY.fillna("").str.lower().str.replace(" ", "").str.replace(".", "").map(nm)
wf = st.STATION_NAME.fillna("").str.contains(r"wellfield|well field|\bWF\b|wellfld|pumping|production", case=False, regex=True); print("wellfield-like SWFWMD stations excluded:", int(wf.sum()), "of", len(st))
keep_ids = set(st[~wf].STATION_NO)
rows = []
for f in glob.glob(str(HERE / "swfwmd/series/*.csv.gz")):
    sid = int(Path(f).name.split(".")[0])
    if sid not in keep_ids: continue
    d = pd.read_csv(f); d["date"] = pd.to_datetime(d.Timestamp.str[:10], errors="coerce"); d = d.dropna(subset=["date", "Value"]); d = d[(d.date >= "2004-01-01") & (d.date <= "2024-12-31")]
    if len(d) < 365: continue
    d["ym"] = d.date.dt.to_period("M").astype(str); d["mon"] = d.date.dt.month
    g = d.groupby(["ym", "mon"]).agg(lvl_max=("Value", "max"), n=("Value", "size")).reset_index(); g = g[g.n >= 20]; g["site"] = sid; rows.append(g)
sm = pd.concat(rows).merge(st[["STATION_NO", "county_code"]], left_on="site", right_on="STATION_NO").dropna(subset=["county_code"])
clim = sm.groupby(["site", "mon"]).lvl_max.agg(["mean", "std", "count"]).reset_index(); sm = sm.merge(clim, on=["site", "mon"]); sm = sm[sm["count"] >= 6]; sm["z"] = (sm.lvl_max - sm["mean"]) / sm["std"].replace(0, np.nan); sm = sm.dropna(subset=["z"])
cm_sw = sm.groupby(["county_code", "ym"]).agg(wt_sw=("z", "mean"), n_sw=("site", "nunique")).reset_index()
cm_us = pd.read_csv(AD / "county_month_well_anomaly.csv", dtype={"county_cd": str}).rename(columns={"county_cd": "county_code", "wt_z": "wt_us", "n_sites": "n_us"}); cm_us["county_code"] = cm_us.county_code.str.zfill(3)
cm = cm_sw.merge(cm_us[["county_code", "ym", "wt_us", "n_us"]], on=["county_code", "ym"], how="outer")
cm["wt_z"] = cm[["wt_sw", "wt_us"]].mean(axis=1); cm["n_sites"] = cm[["n_sw", "n_us"]].fillna(0).sum(axis=1); cm = cm[cm.n_sites >= 2]
cm.to_csv(HERE / "county_month_well_anomaly_combined_v2.csv", index=False); print("county-months", len(cm), "counties", cm.county_code.nunique())
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(cm[["county_code", "ym", "wt_z", "n_sites"]].rename(columns={"ym": "loss_ym"}), on=["county_code", "loss_ym"], how="inner")
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
p["z_w"], p["z_r"], p["z_rs"], p["z_wt"] = zl(p.w), zl(p.r), zl(p.r_sum.fillna(0)), zz(p.wt_z); p["cl"] = p.year.astype(str); p["Txzw"], p["Txzr"], p["Txwt"] = p["T"] * p.z_w, p["T"] * p.z_r, p["T"] * p.z_wt
for t in (18, 25, 33): p[f"relu{t}"] = np.maximum(p.w - t, 0)
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, src=None, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); col = src or target; a[col] = a.groupby("county_code")[col].transform(lambda x: rng.permutation(x.values))
        if src: a[target] = a["T"] * a[src]
        null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
out = {"counties": int(p.county_code.nunique()), "treated": int(p["T"].sum())}
base = ["relu18", "relu25", "relu33", "z_r", "z_rs"]
for name, df in {"all": p, "nonstorm_T0": p[p["T"] == 0], "storm_T1": p[p["T"] == 1]}.items():
    r = fe_reg(df, "d_w", base + ["z_wt"], True); pm = perm(df, "d_w", base + ["z_wt"], "z_wt"); out[f"main_{name}"] = {"coef": f(r)["z_wt"], "perm": pm}; print(name, "main", f(r)["z_wt"], pm)
xs = ["T", "z_w", "z_r", "z_wt", "Txzw", "Txzr", "Txwt"]; r = fe_reg(p, "d_w", xs, True); pm = perm(p, "d_w", xs, "Txwt", "z_wt", seed=1); out["T_x_wt"] = {"coef": f(r)["Txwt"], "perm": pm}; print("T x wt (equal-source, wellfields excluded):", f(r)["Txwt"], pm)
ridge = {"105", "055", "057", "101"}  # Polk, Highlands, Hillsborough, Pasco: Ridge / Tampa Bay wellfield region
for name, df in {"excluding_ridge_tampa": p[~p.county_code.isin(ridge)], "ridge_tampa_only": p[p.county_code.isin(ridge)]}.items():
    if df["T"].sum() < 15: continue
    r = fe_reg(df, "d_w", xs, True); pm = perm(df, "d_w", xs, "Txwt", "z_wt", seed=3); out[f"T_x_wt_{name}"] = {"coef": f(r)["Txwt"], "perm": pm, "counties": int(df.county_code.nunique()), "treated": int(df["T"].sum())}; print(name, f(r)["Txwt"], pm, "counties", df.county_code.nunique())
json.dump(out, open(HERE / "refine_combined.json", "w"), indent=1, default=float); print("DONE")
