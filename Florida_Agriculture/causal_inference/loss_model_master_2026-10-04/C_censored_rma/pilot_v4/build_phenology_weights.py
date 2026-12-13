#!/usr/bin/env python3
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
cal = json.load(open(HERE.parents[3] / "crop_calendar.json"))["calendars"]
cal["Tobacco_manual"] = {"type": "annual", "by_region": {"N": {"plantings": [{"start": "03-15", "maturity_days": 120}]}}, "harvest_months": [6, 7, 8], "note": "manual: UF/IFAS flue-cured tobacco transplant mid-March, harvest Jun-Aug"}
# Initial value (adopted 2026-10-19, AU): phi = max(progress, s) while a planting is in the field (0 <= t <= maturity + 21 d), s = establishment-cost
# share of season cost from Florida_Agriculture/crop_initial_value.csv (UF/IFAS, UGA budgets). PHI0_OFF=1 reproduces the pre-2026-10-19 tables.
import os as _os, csv as _csv
IV = {} if _os.environ.get("PHI0_OFF") == "1" else {r["calendar_key"]: float(r["establishment_share"]) for r in _csv.DictReader(open(HERE.parents[3] / "crop_initial_value.csv", encoding="utf-8"))}
def s0_of(key): return float(IV.get(key, 0.0))
def monthly_value_fraction(entry, s0=0.0):
    days = pd.date_range("2001-01-01", "2001-12-31", freq="D"); vf = np.zeros(len(days)); regions = entry.get("by_region") or {"ALL": {"plantings": entry.get("plantings", [])}}
    acc = np.zeros(len(days))
    for reg, spec in regions.items():
        v = np.zeros(len(days)); infield = np.zeros(len(days), dtype=bool)
        for pl in spec["plantings"]:
            start = pd.Timestamp(f"2001-{pl['start']}"); mat = pl["maturity_days"]
            for d0 in (start, start - pd.DateOffset(years=1), start + pd.DateOffset(years=1)):
                for i, d in enumerate(days):
                    t = (d - d0).days
                    if 0 <= t <= mat: v[i] = max(v[i], t / mat)
                    if 0 <= t <= mat + 21: infield[i] = True
        acc += np.where(infield, np.maximum(v, s0), v)   # sunk establishment cost is at risk from planting day
    acc /= len(regions)
    # amendment 1: value stays at 1.0 through the calendar's harvest months once a planting has matured
    hm = set(entry.get("harvest_months", []))
    if hm:
        matured = np.zeros(len(days), dtype=bool)
        for reg, spec in regions.items():
            for pl in spec["plantings"]:
                start = pd.Timestamp(f"2001-{pl['start']}"); mat = pl["maturity_days"]
                for d0 in (start, start - pd.DateOffset(years=1), start + pd.DateOffset(years=1)):
                    for i, d in enumerate(days):
                        t = (d - d0).days
                        if mat <= t <= mat + 120 and d.month in hm: matured[i] = True
        acc = np.where(matured, 1.0, acc)
    return pd.Series(acc, index=days).groupby(days.month).mean()
cells = pd.read_csv(HERE.parent / "insurance_cells_liability_by_coverage_level.csv.gz", dtype={"commodity_code": str})
liab = cells.groupby("commodity_code").liability.sum()
MAP = {"vegetable": {"0086": "Tomatoes", "0083": "Peppers", "0044": "SweetCorn", "0084": "Potatoes", "0072": "Cabbage", "0105": "SnapBeans", "0132": "Cucurbits"},
       "peanut": {"0075": "Peanuts"}, "cotton": {"0021": "Cotton"}, "grain_oilseed": {"0041": "FieldCorn", "0081": "Soybeans", "0011": "SmallGrains", "0016": "SmallGrains", "0051": "Sorghum", "0018": "FieldCorn"},
       "tobacco": {"0229": "Tobacco_manual"}}
rows = []; detail = {}
for g, cm in MAP.items():
    w = np.array([liab.get(c, 0.0) for c in cm]); w = w / w.sum()
    series = {c: monthly_value_fraction(cal[k], s0_of(k)) for c, k in cm.items()}
    detail[g] = {cm[c]: series[c].round(3).to_dict() for c in cm}
    p = sum(wi * series[c] for wi, c in zip(w, cm))
    for m in range(1, 13): rows.append({"group": g, "month": m, "p": float(max(p[m], 0.02))})
for g in ["citrus", "sugarcane", "other_fruit"]:
    for m in range(1, 13): rows.append({"group": g, "month": m, "p": 1.0})
P = pd.DataFrame(rows); P.to_csv(HERE / "phenology_weights.csv", index=False)
json.dump({"per_calendar_monthly_value_fraction": detail, "liability_weights": {g: {cm[c]: float(liab.get(c, 0.0)) for c in cm} for g, cm in MAP.items()}}, open(HERE / "phenology_weights_detail.json", "w"), indent=2)
print(P.pivot(index="group", columns="month", values="p").round(2).to_string())
