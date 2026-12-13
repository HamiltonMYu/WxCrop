#!/usr/bin/env python3
"""Build county x commodity x plan x commodity-year insurance cells with liability BY COVERAGE LEVEL (SOB),
and a long table of cause-of-loss indemnity by loss month (COL). This is the input for the censored
damage-fraction model: a zero-indemnity cell says only that damage stayed under the deductible mixture.
"""
from __future__ import annotations
import glob, json, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
R = Path("/path/to/WxCrop/research/ipwt_daily")
SOB_FILES = sorted(glob.glob(str(R / "rma_hurricane_expansion_2026_10_01/sources/sobcov_20*_fl.txt.gz"))) + \
            [str(R / "positive_sample_review_2026_10_01/sources/sobcov_2024_fl.txt.gz"), str(R / "positive_sample_review_2026_10_01/sources/sobcov_2025_fl.txt.gz")]
COL = R / "sample_expansion_2026_10_01/florida_parsed.csv.gz"
EXPO = R / "rma_hurricane_expansion_2026_10_01/annual_exposure.csv"
PLANS = {"01", "02", "03", "44", "50", "90"}
SOB_COLS = ["year","st","state","county_code","county","commodity_code","commodity","plan_code","plan","cov_cat","delivery","cov_level",
            "pol_sold","pol_prem","pol_ind","units_prem","units_ind","qty_type","net_qty","endorsed","liability","premium","subsidy",
            "st_subsidy","add_subsidy","efa","indemnity","loss_ratio"]
KEY = ["commodity_year", "county_code", "commodity_code", "plan_code"]

def main() -> None:
    expo = pd.read_csv(EXPO, dtype=str)
    named = set(expo.loc[expo.named_crop_screen == "True", "commodity_code"].str.zfill(4))
    frames = []
    for f in SOB_FILES:
        d = pd.read_csv(f, sep="|", header=None, names=SOB_COLS, dtype=str, keep_default_na=False)
        for c in SOB_COLS: d[c] = d[c].str.strip()
        frames.append(d)
    sob = pd.concat(frames, ignore_index=True).rename(columns={"year": "commodity_year"})
    sob["commodity_code"] = sob.commodity_code.str.zfill(4); sob["plan_code"] = sob.plan_code.str.zfill(2); sob["county_code"] = sob.county_code.str.zfill(3)
    for c in ["cov_level", "liability", "indemnity", "premium", "net_qty"]: sob[c] = pd.to_numeric(sob[c], errors="coerce")
    sob = sob[sob.plan_code.isin(PLANS) & sob.commodity_code.isin(named) & (sob.liability > 0)].copy()
    # Dollar/CAT coverage categories: CAT (cov_cat 'C') is 50% coverage at 55% price; keep flag
    sob["is_cat"] = sob.cov_cat.eq("C")
    cells = sob.groupby(KEY).agg(liability=("liability", "sum"), annual_indemnity=("indemnity", "sum"), premium=("premium", "sum"),
                                 commodity=("commodity", "first"), county=("county", "first"),
                                 cat_liability=("liability", lambda s: s[sob.loc[s.index, "is_cat"]].sum())).reset_index()
    wide = sob.pivot_table(index=KEY, columns="cov_level", values="liability", aggfunc="sum", fill_value=0.0)
    wide.columns = [f"L_cov_{c:.2f}" for c in wide.columns]
    cells = cells.merge(wide.reset_index(), on=KEY, how="left", validate="one_to_one")
    lcols = [c for c in cells.columns if c.startswith("L_cov_")]
    assert np.allclose(cells[lcols].sum(axis=1), cells.liability, rtol=1e-9, atol=1e-6)
    levels = np.array([float(c.split("_")[-1]) for c in lcols])
    cells["liability_weighted_cov_level"] = (cells[lcols].values * levels).sum(axis=1) / cells.liability
    cells["liability_weighted_deductible"] = 1 - cells.liability_weighted_cov_level

    col = pd.read_csv(COL, dtype=str, keep_default_na=False, low_memory=False)
    col["commodity_code"] = col.commodity_code.str.zfill(4); col["plan_code"] = col.plan_code.str.zfill(2); col["county_code"] = col.county_code.str.zfill(3)
    col["indemnity_usd"] = pd.to_numeric(col.indemnity_cents, errors="coerce") / 100
    col = col[col.plan_code.isin(PLANS) & col.commodity_code.isin(named) & col.commodity_year.astype(int).between(2004, 2025)].copy()
    col["loss_ym"] = np.where(col.actual_loss_month_known == "True", col.loss_year.str.zfill(4) + "-" + col.loss_month.str.zfill(2), "")
    ind = col.groupby(KEY + ["cause_code", "cause", "loss_ym"]).agg(indemnity_usd=("indemnity_usd", "sum"), rows=("indemnity_usd", "size")).reset_index()
    ind = ind.merge(cells[KEY + ["liability", "liability_weighted_deductible"]], on=KEY, how="left", validate="many_to_one", indicator=True)
    unmatched = ind[ind._merge == "left_only"]
    ind["loss_cost"] = ind.indemnity_usd / ind.liability
    # Lower-bound damage fraction implied by a positive payout under the liability-weighted deductible (point approx.)
    ind["d_point_approx"] = np.clip(ind.liability_weighted_deductible + (1 - ind.liability_weighted_deductible) * ind.loss_cost, 0, 1)

    summ = {"sob_files": len(SOB_FILES), "cells": int(len(cells)), "cells_years": [int(cells.commodity_year.min()), int(cells.commodity_year.max())],
            "counties": int(cells.county_code.nunique()), "commodities": int(cells.commodity_code.nunique()),
            "coverage_levels": [float(l) for l in levels],
            "liability_share_by_cov_level": {c: float(cells[c].sum() / cells.liability.sum()) for c in lcols},
            "cat_liability_share": float(cells.cat_liability.sum() / cells.liability.sum()),
            "col_indemnity_rows": int(len(ind)), "col_rows_unmatched_to_sob_cell": int(len(unmatched)),
            "col_unmatched_usd": float(unmatched.indemnity_usd.sum()), "col_total_usd": float(ind.indemnity_usd.sum()),
            "indemnity_by_cause_usd": ind.groupby("cause").indemnity_usd.sum().sort_values(ascending=False).head(12).round(0).to_dict(),
            "loss_month_unknown_usd": float(ind.loc[ind.loss_ym == "", "indemnity_usd"].sum()),
            "input_sha256": {Path(f).name: hashlib.sha256(Path(f).read_bytes()).hexdigest()[:16] for f in SOB_FILES[:3]} | {"florida_parsed": hashlib.sha256(COL.read_bytes()).hexdigest()[:16]},
            "note": "Deductible from liability-weighted coverage level is an approximation; the model should integrate over the L_cov_* mixture, not use the weighted mean."}
    cells.to_csv(HERE / "insurance_cells_liability_by_coverage_level.csv.gz", index=False, compression="gzip")
    ind.drop(columns=["_merge"]).to_csv(HERE / "indemnity_by_cause_loss_month.csv.gz", index=False, compression="gzip")
    (HERE / "label_table_summary.json").write_text(json.dumps(summ, indent=2, default=float))
    print(json.dumps(summ, indent=1, default=float))

if __name__ == "__main__":
    main()
