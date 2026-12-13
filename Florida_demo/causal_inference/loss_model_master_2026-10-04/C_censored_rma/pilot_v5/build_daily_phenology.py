#!/usr/bin/env python3
import json, re, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; V4 = HERE.parent / "pilot_v4"
import importlib.util, sys
spec = importlib.util.spec_from_file_location("bp", V4 / "build_phenology_weights.py")
src = (V4 / "build_phenology_weights.py").read_text()
# reuse the daily curve function by exec'ing only the definitions (file also writes outputs at import; so re-implement the call here)
ns = {"__file__": str(V4 / "build_phenology_weights.py")}; exec(src.split("cells = pd.read_csv")[0], ns)   # defines cal, monthly_value_fraction
cal = ns["cal"]; days = pd.date_range("2001-01-01", "2001-12-31", freq="D")
s0_of = ns["s0_of"]   # establishment-cost share per calendar key (crop_initial_value.csv; PHI0_OFF=1 -> 0), adopted 2026-10-19 (AU)
def daily_curve(entry, s0=0.0):
    regions = entry.get("by_region") or {"ALL": {"plantings": entry.get("plantings", [])}}; acc = np.zeros(len(days))
    for reg, spec in regions.items():
        v = np.zeros(len(days)); infield = np.zeros(len(days), dtype=bool)
        for pl in spec["plantings"]:
            start = pd.Timestamp(f"2001-{pl['start']}"); mat = pl["maturity_days"]
            for d0 in (start, start - pd.DateOffset(years=1), start + pd.DateOffset(years=1)):
                t = np.array([(d - d0).days for d in days]); m = (t >= 0) & (t <= mat); v[m] = np.maximum(v[m], t[m] / mat); infield |= (t >= 0) & (t <= mat + 21)
        acc += np.where(infield, np.maximum(v, s0), v)   # phi = max(progress, s) while a planting is in the field
    acc /= len(regions); hm = set(entry.get("harvest_months", []))
    if hm:
        matured = np.zeros(len(days), dtype=bool)
        for reg, spec in regions.items():
            for pl in spec["plantings"]:
                start = pd.Timestamp(f"2001-{pl['start']}"); mat = pl["maturity_days"]
                for d0 in (start, start - pd.DateOffset(years=1), start + pd.DateOffset(years=1)):
                    t = np.array([(d - d0).days for d in days]); matured |= (t >= mat) & (t <= mat + 120) & (np.array([d.month in hm for d in days]) | (t <= mat + 21))  # amendment: no gap between maturity and the first harvest month
        acc = np.where(matured, 1.0, acc)
    return pd.Series(acc, index=days.dayofyear)
cells = pd.read_csv(HERE.parent / "insurance_cells_liability_by_coverage_level.csv.gz", dtype={"commodity_code": str}); liab = cells.groupby("commodity_code").liability.sum()
MAP = {"vegetable": {"0086": "Tomatoes", "0083": "Peppers", "0044": "SweetCorn", "0084": "Potatoes", "0072": "Cabbage", "0105": "SnapBeans", "0132": "Cucurbits"}, "peanut": {"0075": "Peanuts"}, "cotton": {"0021": "Cotton"},
       "grain_oilseed": {"0041": "FieldCorn", "0081": "Soybeans", "0011": "SmallGrains", "0016": "SmallGrains", "0051": "Sorghum", "0018": "FieldCorn"}, "tobacco": {"0229": "Tobacco_manual"}}
daily = {}
for g, cm in MAP.items():
    w = np.array([liab.get(c, 0.0) for c in cm]); w = w / w.sum(); daily[g] = sum(wi * daily_curve(cal[k], s0_of(k)) for wi, k in zip(w, cm.values())).clip(lower=0.02)
for g in ["citrus", "sugarcane", "other_fruit"]: daily[g] = pd.Series(1.0, index=days.dayofyear)
Dd = pd.DataFrame(daily); Dd.index.name = "doy"; Dd.to_csv(HERE / "phenology_daily.csv")
# storm-day weights per county-month: strongest storm's closest-approach date
S = pd.read_csv(HERE.parent / "pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S["closest_time"] = pd.to_datetime(S.closest_time)
top = S.sort_values("w_h_p90", ascending=False).drop_duplicates(["county_code", "loss_ym"])[["county_code", "loss_ym", "closest_time"]]; top["doy"] = top.closest_time.dt.dayofyear
rows = []
for r in top.itertuples():
    for g in Dd.columns: rows.append({"county_code": r.county_code, "loss_ym": r.loss_ym, "group": g, "pheno_w_day": float(Dd.loc[min(r.doy, 365), g])})
pd.DataFrame(rows).to_csv(HERE / "phenology_stormday_weights.csv", index=False)
print(Dd.loc[[244, 258, 271, 274, 283, 288, 300], ["vegetable", "peanut", "cotton"]].round(2).to_string())  # Sep 1, Sep 15, Sep 28, Oct 1, Oct 10, Oct 15, Oct 27
