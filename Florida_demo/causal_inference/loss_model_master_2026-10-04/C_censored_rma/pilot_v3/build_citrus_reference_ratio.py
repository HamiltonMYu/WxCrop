#!/usr/bin/env python3
"""R(county, commodity_year) = citrus liability / (previous-season county all-citrus boxes x statewide $/box of that season)."""
import pandas as pd, numpy as np, json
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent.parent
cells = pd.read_csv(M / "C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz", dtype={"county_code": str, "commodity_code": str, "plan_code": str})
CIT = ["0201","0202","0203","0227","0245","0246","0247","0248","0249","0251","0252","0309","1302"]
L = cells[cells.commodity_code.isin(CIT)].groupby(["county_code", "commodity_year"]).liability.sum().reset_index()
panel = pd.read_csv(M / "E_multisource/nass_citrus_county_panel/county_all_citrus_production_panel_1999_2025.csv")
storm = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str})
name2code = {n.replace(" ", "").replace(".", ""): c for n, c in storm[["county", "county_code"]].drop_duplicates().values}
panel["county_code"] = panel.county.map(name2code)
price = pd.read_csv(M.parent / "baseline_harvest_anchor_2026-09-07/florida_orange_annual_absolute_series.csv")[["YEAR", "gross_value_per_box_usd"]].rename(columns={"YEAR": "season_end_year"})
price["gross_value_per_box_usd"] = price.gross_value_per_box_usd.ffill().bfill()
# citrus commodity year cy covers Mar(cy-1)..Feb(cy): the last completed season before the storm window is season_end_year = cy-1
prev = panel[["county_code", "season_end_year", "all_citrus_kbox"]].merge(price, on="season_end_year", how="left")
prev["commodity_year"] = prev.season_end_year + 1
prev["prev_value_usd"] = prev.all_citrus_kbox * 1000 * prev.gross_value_per_box_usd
R = L.merge(prev[["county_code", "commodity_year", "prev_value_usd", "all_citrus_kbox", "gross_value_per_box_usd"]], on=["county_code", "commodity_year"], how="left")
R["R"] = R.liability / R.prev_value_usd
R["log_R"] = np.log(R.R.clip(lower=0.05, upper=20))
R.to_csv(HERE / "citrus_reference_ratio.csv", index=False)
print(R.groupby("commodity_year").apply(lambda g: pd.Series({"n": len(g), "n_with_R": g.R.notna().sum(), "liab_weighted_R": np.average(g.R.fillna(g.R.median()), weights=g.liability) if g.R.notna().any() else np.nan})).round(2).to_string())
