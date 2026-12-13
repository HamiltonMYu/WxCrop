"""SWFWMD shallow wells -> station-month max level anomaly (z by station x calendar month) -> county-month mean; merge with USGS (AD) county-month; coverage report; rerun AD main-effect and wind x water-table tests on the expanded panel."""
import glob, json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"; AD = M / "AD_usgs_wells"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])
st = pd.read_csv(HERE / "swfwmd/stations_gw_lastrecord_joined.csv").drop_duplicates("STATION_NO")
names = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", usecols=["county_code", "county"], dtype={"county_code": str}).drop_duplicates(); names["county_code"] = names.county_code.str.zfill(3)
nm = {c.lower().replace(" ", "").replace(".", ""): k for c, k in zip(names.county, names.county_code)}
fl = json.load(open("/path/to/WxCrop/web/data/fl_counties.geojson"))["features"]; nm.update({f["properties"]["NAME"].lower().replace(" ", "").replace(".", ""): f["properties"]["COUNTY"] for f in fl})
st["county_code"] = st.COUNTY.fillna("").str.lower().str.replace(" ", "").str.replace(".", "").map(nm)
rows = []
for f in glob.glob(str(HERE / "swfwmd/series/*.csv.gz")):
    sid = int(Path(f).name.split(".")[0]); d = pd.read_csv(f); d = d[d["Quality Code"].isin([1, 2, 3, 100, 120, 140]) | d["Quality Code"].isna()]  # keep good/estimated/edited
    d["date"] = pd.to_datetime(d.Timestamp.str[:10], errors="coerce"); d = d.dropna(subset=["date", "Value"]); d = d[(d.date >= "2004-01-01") & (d.date <= "2024-12-31")]
    if len(d) < 365: continue
    d["ym"] = d.date.dt.to_period("M").astype(str); d["mon"] = d.date.dt.month
    g = d.groupby(["ym", "mon"]).agg(lvl_max=("Value", "max"), n=("Value", "size")).reset_index(); g = g[g.n >= 20]; g["site"] = sid; rows.append(g)
sm = pd.concat(rows, ignore_index=True).merge(st[["STATION_NO", "county_code"]], left_on="site", right_on="STATION_NO", how="left").dropna(subset=["county_code"])
clim = sm.groupby(["site", "mon"]).lvl_max.agg(["mean", "std", "count"]).reset_index(); sm = sm.merge(clim, on=["site", "mon"]); sm = sm[sm["count"] >= 6]
sm["z"] = (sm.lvl_max - sm["mean"]) / sm["std"].replace(0, np.nan); sm = sm.dropna(subset=["z"])
print("SWFWMD stations with >=1 yr in 2004-2024:", sm.site.nunique(), "station-months", len(sm))
cm_sw = sm.groupby(["county_code", "ym"]).agg(wt_z=("z", "mean"), n_sites=("site", "nunique")).reset_index(); cm_sw["src"] = "SWFWMD"
cm_us = pd.read_csv(AD / "county_month_well_anomaly.csv", dtype={"county_cd": str}).rename(columns={"county_cd": "county_code", "ym": "ym"}); cm_us["county_code"] = cm_us.county_code.str.zfill(3); cm_us["src"] = "USGS"
# combine: site-weighted mean of the two county-month anomalies
both = pd.concat([cm_sw, cm_us[["county_code", "ym", "wt_z", "n_sites", "src"]]]); cm = both.groupby(["county_code", "ym"]).apply(lambda g: pd.Series({"wt_z": np.average(g.wt_z, weights=g.n_sites), "n_sites": int(g.n_sites.sum()), "src": "+".join(sorted(set(g.src)))})).reset_index()
cm = cm[cm.n_sites >= 2]; cm.to_csv(HERE / "county_month_well_anomaly_combined.csv", index=False)
cov = cm.groupby("county_code").agg(months=("ym", "size"), sites_med=("n_sites", "median"), src=("src", lambda s: "+".join(sorted(set("+".join(s).split("+")))))).reset_index()
print("counties with >=2 shallow sites (combined):", len(cov)); print(cov.sort_values("sites_med", ascending=False).to_string())
by_year = cm.assign(year=cm.ym.str[:4]).groupby("year").county_code.nunique(); print("counties per year:", by_year.to_dict())
# ---- panel + tests (AD §2-3 design with piecewise-linear wind)
p = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "loss_ym", "r_sum"]).drop_duplicates(["county_code", "loss_ym"]); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
p = p.merge(u, on=["county_code", "loss_ym"], how="left").merge(cm.rename(columns={"ym": "loss_ym"}), on=["county_code", "loss_ym"], how="inner")
tot_liab = pd.read_csv(AB / "panel_FL_county_group_month.csv.gz").liability.sum(); print("panel rows", len(p), "counties", p.county_code.nunique(), "treated", int(p["T"].sum()), "share of FL liability covered: %.2f" % (p.liability.sum() / tot_liab))
zz = lambda x: (x - x.mean()) / x.std(); zl = lambda x: zz(np.log1p(x))
p["z_w"], p["z_r"], p["z_rs"], p["z_h"] = zl(p.w), zl(p.r), zl(p.r_sum.fillna(0)), zl(p.h); p["z_wt"] = zz(p.wt_z); p["cl"] = p.year.astype(str)
for t in (18, 25, 33): p[f"relu{t}"] = np.maximum(p.w - t, 0)
p["Txzw"], p["Txzr"], p["Txwt"], p["Txh"] = p["T"] * p.z_w, p["T"] * p.z_r, p["T"] * p.z_wt, p["T"] * p.z_h
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
def perm(df, y, xs, target, src=None, n=200, seed=0):
    rng = np.random.default_rng(seed); obs = fe_reg(df, y, xs, True)[target]["beta"]; null = []
    for _ in range(n):
        a = df.copy(); col = src or target; a[col] = a.groupby("county_code")[col].transform(lambda x: rng.permutation(x.values))
        if src: a[target] = a["T"] * a[src]
        null.append(fe_reg(a, y, xs, True)[target]["beta"])
    return {"obs": float(obs), "null_p95_abs": float(np.quantile(np.abs(null), 0.95)), "p_two_sided": float((np.abs(null) >= abs(obs)).mean())}
out = {"coverage": {"counties": int(len(cov)), "liability_share": round(float(p.liability.sum() / tot_liab), 3), "treated_county_months": int(p["T"].sum())}}
base = ["relu18", "relu25", "relu33", "z_r", "z_rs"]
for name, df in {"all": p, "nonstorm_T0": p[p["T"] == 0], "storm_T1": p[p["T"] == 1]}.items():
    r = fe_reg(df, "d_w", base + ["z_wt"], True); pm = perm(df, "d_w", base + ["z_wt"], "z_wt"); out[f"main_{name}"] = {"coef": f(r)["z_wt"], "perm": pm}; print(name, "main wt", f(r)["z_wt"], pm)
xs = ["T", "z_w", "z_r", "z_wt", "Txzw", "Txzr", "Txwt"]; r = fe_reg(p, "d_w", xs, True); pm = perm(p, "d_w", xs, "Txwt", "z_wt", seed=1); out["T_x_wt"] = {"coef": f(r)["Txwt"], "perm": pm}; print("T x wt (combined wells):", f(r)["Txwt"], pm)
xs = ["T", "z_w", "z_r", "z_h", "Txzw", "Txzr", "Txh"]; r = fe_reg(p, "d_w", xs, True); out["T_x_nwm_h_same_panel"] = f(r)["Txh"]; print("T x NWM h, same panel:", f(r)["Txh"])
for g in ("citrus", "vegetable", "cotton", "peanut", "grain_oilseed"):
    d = p[p.group == g]
    if d.county_code.nunique() < 8 or d["T"].sum() < 20: continue
    r = fe_reg(d, "d_w", ["T", "z_w", "z_r", "z_wt", "Txzw", "Txzr", "Txwt"], True); out[f"T_x_wt_{g}"] = f(r)["Txwt"]; print(f"  {g:14s} n={r['n']} T x wt", f(r)["Txwt"])
json.dump(out, open(HERE / "combined_wells_test.json", "w"), indent=1, default=float); print("DONE")
