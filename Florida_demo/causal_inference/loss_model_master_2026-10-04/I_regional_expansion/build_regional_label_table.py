#!/usr/bin/env python3
"""Regional (9-state) RMA cells with liability by coverage level + indemnity by cause x loss month, 2004-2025."""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; SRC = HERE / "sources"
PLANS = {"01", "02", "03", "44", "50", "90"}
GROUPS = {"citrus": ["0201","0202","0203","0227","0238","0245","0246","0247","0248","0249","0251","0252","0309","1302"], "sugarcane": ["0038"], "peanut": ["0075"], "cotton": ["0021","0022"],
          "grain_oilseed": ["0011","0016","0018","0041","0051","0059","0081","0091","0078","0396"], "tobacco": ["0229"],
          "vegetable": ["0013","0044","0047","0072","0083","0084","0086","0105","0132","0156"], "other_fruit": ["0012","0019","0034","0053","0054","0020"]}
GMAP = {c: g for g, cs in GROUPS.items() for c in cs}
SOB_COLS = ["commodity_year","state_code","state","county_code","county","commodity_code","commodity","plan_code","plan","cov_cat","delivery","cov_level","pol_sold","pol_prem","pol_ind","units_prem","units_ind","qty_type","net_qty","endorsed","liability","premium","subsidy","st_subsidy","add_subsidy","efa","indemnity","loss_ratio"]
COL_COLS = ["commodity_year","state_code","state","county_code","county","commodity_code","commodity","plan_code","plan","cov_cat","stage","cause_code","cause","loss_month","loss_month_name","loss_year","pol_prem","pol_ind","net_planted","endorsed","liability","premium","producer_premium","subsidy","st_subsidy","add_subsidy","efa","determined_qty","indemnity","loss_ratio"]
def load(kind, cols):
    fr = []
    for f in sorted(glob.glob(str(SRC / f"{kind}_20*_gulfatl.txt.gz"))):
        d = pd.read_csv(f, sep="|", header=None, names=cols, dtype=str, keep_default_na=False)
        for c in cols: d[c] = d[c].str.strip()
        fr.append(d)
    d = pd.concat(fr, ignore_index=True)
    for c in ["commodity_code"]: d[c] = d[c].str.zfill(4)
    d["plan_code"] = d.plan_code.str.zfill(2); d["county_code"] = d.county_code.str.zfill(3); d["geoid"] = d.state_code.str.zfill(2) + d.county_code
    return d
sob = load("sobcov", SOB_COLS)
for c in ["cov_level", "liability", "indemnity"]: sob[c] = pd.to_numeric(sob[c], errors="coerce")
sob = sob[sob.plan_code.isin(PLANS) & sob.commodity_code.isin(GMAP) & (sob.liability > 0) & (sob.county_code != "999")].copy()
sob["group"] = sob.commodity_code.map(GMAP); sob["commodity_year"] = sob.commodity_year.astype(int)
KEY = ["geoid", "commodity_code", "plan_code", "commodity_year"]
cells = sob.groupby(KEY).agg(state=("state", "first"), county=("county", "first"), group=("group", "first"), liability=("liability", "sum"), annual_indemnity=("indemnity", "sum")).reset_index()
wide = sob.pivot_table(index=KEY, columns="cov_level", values="liability", aggfunc="sum", fill_value=0.0); wide.columns = [f"L_cov_{c:.2f}" for c in wide.columns]
cells = cells.merge(wide.reset_index(), on=KEY, how="left")
col = load("colsom", COL_COLS); col["indemnity_usd"] = pd.to_numeric(col.indemnity, errors="coerce"); col["commodity_year"] = col.commodity_year.astype(int)
col = col[col.plan_code.isin(PLANS) & col.commodity_code.isin(GMAP) & (col.county_code != "999")].copy()
col["loss_ym"] = np.where(col.loss_month.str.len() > 0, col.loss_year.str.zfill(4) + "-" + col.loss_month.str.zfill(2), "")
ind = col.groupby(KEY + ["cause_code", "cause", "loss_ym"]).indemnity_usd.sum().reset_index()
ind = ind.merge(cells[KEY + ["liability", "group", "state"]], on=KEY, how="left", indicator=True)
summ = {"cells": int(len(cells)), "states": cells.groupby("state").size().to_dict(), "counties": int(cells.geoid.nunique()), "coverage_levels": sorted(c for c in cells.columns if c.startswith("L_cov_")),
        "indemnity_rows": int(len(ind)), "unmatched_rows": int((ind._merge == "left_only").sum()), "unmatched_usd": float(ind.loc[ind._merge == "left_only", "indemnity_usd"].sum()),
        "hurricane_usd_by_state": (ind[ind.cause_code.isin(["92","47","46"])].groupby("state").indemnity_usd.sum() / 1e6).round(1).to_dict(),
        "hurricane_usd_total_M": float(ind[ind.cause_code.isin(["92","47","46"])].indemnity_usd.sum() / 1e6),
        "unmapped_commodities_liability_B": float(load("sobcov", SOB_COLS).pipe(lambda d: pd.to_numeric(d.liability, errors="coerce")[~d.commodity_code.isin(GMAP) & d.plan_code.isin(PLANS)].sum()) / 1e9)}
cells.to_csv(HERE / "regional_cells.csv.gz", index=False, compression="gzip"); ind.drop(columns="_merge").to_csv(HERE / "regional_indemnity_by_cause_month.csv.gz", index=False, compression="gzip")
json.dump(summ, open(HERE / "regional_label_summary.json", "w"), indent=2, default=float); print(json.dumps(summ, indent=1, default=float))
