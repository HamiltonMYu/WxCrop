#!/usr/bin/env python3
"""Florida field-crop county yields (NASS Quick Stats cache of L) vs the deployed hurricane S_g (v2.1, AH_new_S npz).
Mirrors the citrus production check: county-season yield anomaly against the storm-season maximum of daily S_g.
Anomaly = log yield - median log yield of the same county and crop in storm-free years within +-6 years (>=3 refs);
storm-free = season max county wind (w_day of the npz) < 25 m/s. d_prod = 1 - exp(anomaly)."""
import json, glob, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
zn = np.load(M / "AH_new_S/daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); cs = list(zn["counties"]); G = list(zn["groups"])
S = zn["S"].astype(float); W = zn["w_day"].astype(float); cidx = {c: i for i, c in enumerate(cs)}
yrs = range(2004, 2025); m = {y: (dn >= f"{y}-06-01") & (dn <= f"{y}-11-30") for y in yrs}
gmap = {"COTTON": "cotton", "PEANUTS": "peanut", "CORN": "grain_oilseed", "SOYBEANS": "grain_oilseed"}
rows = []
for f in sorted(glob.glob(str(M / "L_regional_yield_panel/cache/FL_*_YIELD.json"))):
    crop = Path(f).stem.split("_")[1]
    for r in json.load(open(f))["data"]:
        cc = str(r["county_code"]).zfill(3)
        if cc in ("998", "999") or cc not in cidx: continue
        try: v = float(str(r["Value"]).replace(",", ""))
        except ValueError: continue
        y = int(r["year"])
        if y not in m or v <= 0: continue
        gi = G.index(gmap[crop]); rows.append({"cc": cc, "county": r["county_name"], "crop": crop, "year": y, "yield": v,
            "S": float(S[m[y], cidx[cc], gi].max()), "dose": float(W[m[y], cidx[cc]].max())})
Y = pd.DataFrame(rows).drop_duplicates(["cc", "crop", "year"]); Y["ly"] = np.log(Y["yield"]); out = []
for (c, k), g in Y.groupby(["cc", "crop"]):
    for r in g.itertuples():
        ref = g[(g.year != r.year) & (abs(g.year - r.year) <= 6) & (g.dose < 25)]
        out.append({"cc": c, "crop": k, "year": r.year, "base": ref.ly.median() if len(ref) >= 3 else np.nan})
Y = Y.merge(pd.DataFrame(out), on=["cc", "crop", "year"]); Y["anom"] = Y.ly - Y.base; Y["d_prod"] = 1 - np.exp(Y.anom); Y = Y[Y.anom.notna()]
Y.to_csv(HERE / "fl_field_crop_yield_vs_S_2026-11-12.csv", index=False)
def sp(x, y): return (round(float(spearmanr(x, y).correlation), 3), int(len(x))) if len(x) >= 6 else (None, int(len(x)))
res = {"rows": int(len(Y)), "counties": int(Y.cc.nunique()), "crops": {k: int(n) for k, n in Y.crop.value_counts().items()},
       "all": sp(Y.S, Y.d_prod), "dose_ge18": sp(Y[Y.dose >= 18].S, Y[Y.dose >= 18].d_prod), "dose_ge25": sp(Y[Y.dose >= 25].S, Y[Y.dose >= 25].d_prod),
       "by_crop_all": {k: sp(g.S, g.d_prod) for k, g in Y.groupby("crop")}, "by_crop_dose_ge18": {k: sp(g.S, g.d_prod) for k, g in Y[Y.dose >= 18].groupby("crop")},
       "by_year_all_crops": {int(y): {"spearman_n": sp(g.S, g.d_prod), "max_S": round(float(g.S.max()), 3), "mean_d_prod": round(float(g.d_prod.mean()), 3)} for y, g in Y.groupby("year") if g.S.max() > 0.02},
       "by_year_crop": {f"{y}|{k}": sp(g.S, g.d_prod) for (y, k), g in Y.groupby(["year", "crop"]) if g.S.max() > 0.02 and len(g) >= 6},
       "mean_d_prod_by_S_bin": Y.assign(b=pd.cut(Y.S, [-1, 0.01, 0.05, 0.15, 0.4, 1])).groupby("b", observed=True).agg(n=("d_prod", "size"), mean_d=("d_prod", "mean"), med_d=("d_prod", "median")).round(3).reset_index().astype({"b": str}).to_dict("records")}
json.dump(res, open(HERE / "fl_field_crop_yield_check_2026-11-12.json", "w"), indent=1); print(json.dumps(res, indent=1))
