#!/usr/bin/env python3
"""County x crop-group annual sales value V (USD) for Florida from the 2022 Census of Agriculture county sales (via the audited insurance_census_panel),
citrus from the FCS county anchor (A). Field-crop groups split the residual field-crop sales by 2022 RMA liability share. Suppressed cells stay null."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
p = pd.read_csv("/path/to/WxCrop/research/ipwt_daily/monthly_county_grade_2026_10_01/insurance_census_panel.csv", dtype={"county_code": str}, low_memory=False)
c = p[p.census_year == 2022].drop_duplicates("county_code")[["county_code", "county", "crop_sales", "fruit_sales", "vegetable_sales", "horticulture_sales", "crop_sales_status", "fruit_sales_status", "vegetable_sales_status", "horticulture_sales_status"]].copy()
A = pd.read_csv(M / "A_county_citrus_anchor/county_orange_baseline_observed_2023_24.csv"); A["key"] = A.county.str.replace(" ", "").str.lower()
c["key"] = c.county.str.replace(" ", "").str.replace(".", "").str.replace("-", "").str.lower().replace({"desoto": "desoto", "stlucie": "stlucie", "indianriver": "indianriver"})
c = c.merge(A[["key", "value_phd_equiv_usd", "all_citrus_value_on_tree_usd"]], on="key", how="left")
cells = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", dtype={"county_code": str, "commodity_code": str}); cells = cells[cells.commodity_year == 2022]
GMAP = {code: g for g, cs in {"citrus": ["0201","0202","0203","0227","0245","0246","0247","0248","0249","0251","0252","0309","1302"], "sugarcane": ["0038"], "peanut": ["0075"], "cotton": ["0021"], "grain_oilseed": ["0011","0016","0018","0041","0051","0081"], "tobacco": ["0229"], "vegetable": ["0044","0072","0083","0084","0086","0105","0132"], "other_fruit": ["0012","0019"]}.items() for code in cs}
cells["group"] = cells.commodity_code.map(GMAP); liab = cells.groupby(["county_code", "group"]).liability.sum().unstack(fill_value=0)
FIELD = ["sugarcane", "peanut", "cotton", "grain_oilseed", "tobacco"]; rows = []
for r in c.itertuples():
    citrus_v = r.all_citrus_value_on_tree_usd if pd.notna(r.all_citrus_value_on_tree_usd) else 0.0
    veg = r.vegetable_sales if r.vegetable_sales_status == "reported_numeric" else np.nan
    fruit_nc = max(r.fruit_sales - citrus_v, 0.0) if r.fruit_sales_status == "reported_numeric" else np.nan
    field = r.crop_sales - (r.fruit_sales or 0) - (r.vegetable_sales or 0) - (r.horticulture_sales or 0) if r.crop_sales_status == "reported_numeric" else np.nan
    field = max(field, 0.0) if pd.notna(field) else np.nan
    sh = liab.loc[r.county_code, FIELD] if r.county_code in liab.index else pd.Series(0, index=FIELD); sh = sh / sh.sum() if sh.sum() > 0 else sh
    rec = {"county_code": r.county_code, "county": r.county, "citrus": citrus_v if citrus_v > 0 else np.nan, "vegetable": veg, "other_fruit": fruit_nc, "field_crops_total": field}
    for g in FIELD: rec[g] = field * sh[g] if pd.notna(field) and sh.sum() > 0 else np.nan
    rec["note"] = "citrus: FCS 2023-24 on-tree (A); vegetable/fruit: Census 2022 county sales; field groups: residual crop sales split by 2022 RMA liability share; suppressed -> null"
    rows.append(rec)
V = pd.DataFrame(rows); V.to_csv(HERE / "county_group_value_2022.csv", index=False)
print(V[["county", "citrus", "vegetable", "other_fruit", "field_crops_total", "peanut", "cotton", "sugarcane"]].round(0).sort_values("vegetable", ascending=False).head(12).to_string(index=False))
print("state totals ($M):", (V[["citrus", "vegetable", "other_fruit", "field_crops_total"]].sum() / 1e6).round(0).to_dict(), "| counties with vegetable V:", int(V.vegetable.notna().sum()))
