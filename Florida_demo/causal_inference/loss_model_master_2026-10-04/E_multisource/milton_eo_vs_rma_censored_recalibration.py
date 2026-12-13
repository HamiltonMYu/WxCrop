#!/usr/bin/env python3
"""Milton (Oct 2024) citrus: compare the HLS EO value-weighted county damage fraction (relative signal from the 2026-09-07
silver labels) with the RMA-implied damage fraction obtained by inverting the coverage-level mixture on county loss cost.
Purpose: re-anchor EO to RMA (not to the NASS 20% forecast revision), and quantify the scale factor and rank agreement."""
import json
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr, pearsonr
HERE = Path(__file__).resolve().parent
C = HERE.parent / "C_censored_rma"
SIL = HERE.parent.parent / "parcel_silver_label_milton_2026-09-07"
CIT = ["0201","0202","0203","0227","0245","0246","0247","0248","0249","0251","0252","0309","1302"]
LEVELS = np.array([0.50,0.55,0.60,0.65,0.70,0.75,0.80,0.85]); LCOLS = [f"L_cov_{c:.2f}" for c in LEVELS]
def lc_of_d(d, W): return (W * np.maximum(0.0, d[:, None] - (1 - LEVELS)) / LEVELS).sum(axis=1)
def invert(W, lc):
    lo, hi = np.zeros(len(lc)), np.ones(len(lc))
    for _ in range(60):
        mid = (lo + hi) / 2; f = lc_of_d(mid, W); hi = np.where(f >= lc, mid, hi); lo = np.where(f < lc, mid, lo)
    d = (lo + hi) / 2; d[lc <= 0] = 0; return d
cells = pd.read_csv(C / "insurance_cells_liability_by_coverage_level.csv.gz", dtype={"county_code": str, "commodity_code": str, "plan_code": str})
ind = pd.read_csv(C / "indemnity_by_cause_loss_month.csv.gz", dtype={"county_code": str, "commodity_code": str, "plan_code": str, "cause_code": str, "loss_ym": str})
c25 = cells[(cells.commodity_year == 2025) & cells.commodity_code.isin(CIT)]
i = ind[(ind.commodity_year == 2025) & ind.commodity_code.isin(CIT) & (ind.loss_ym == "2024-10") & ind.cause_code.isin(["47","92","46","61","31","51"])]
cty_L = c25.groupby(["county_code", "county"]).agg(liability=("liability", "sum"), **{c: (c, "sum") for c in LCOLS}).reset_index()
cty_I = i.groupby("county_code").indemnity_usd.sum().rename("indemnity_oct2024").reset_index()
cty = cty_L.merge(cty_I, on="county_code", how="left").fillna({"indemnity_oct2024": 0.0})
cty["loss_cost"] = cty.indemnity_oct2024 / cty.liability
W = cty[LCOLS].values / cty.liability.values[:, None]
cty["d_rma_implied"] = invert(W, np.clip(cty.loss_cost.values, 0, 1))
cty["censor_c"] = 1 - np.array([LEVELS[r >= 0.05].max() if (r >= 0.05).any() else LEVELS[r.argmax()] for r in W])
cty["key"] = cty.county.str.replace(" ", "").str.replace(".", "")
eo = pd.read_csv(SIL / "county_external_validation_eo_vs_rma.csv").rename(columns={"COUNTY": "key"})
m = eo.merge(cty, on="key", how="outer", indicator=True)
both = m[m._merge == "both"].copy()
# scale factor k minimizing liability-weighted squared error of k*eo vs d_rma (through origin), positive-indemnity counties only
pos = both[both.indemnity_oct2024 > 0]
k = float((pos.liability * pos.eo_value_weighted_damage_fraction * pos.d_rma_implied).sum() / (pos.liability * pos.eo_value_weighted_damage_fraction ** 2).sum())
out = {"counties_with_both": int(len(both)), "counties_positive_rma": int(len(pos)),
       "spearman_eo_vs_d_rma_all_both": float(spearmanr(both.eo_value_weighted_damage_fraction, both.d_rma_implied).correlation),
       "spearman_eo_vs_d_rma_positive": float(spearmanr(pos.eo_value_weighted_damage_fraction, pos.d_rma_implied).correlation) if len(pos) > 2 else None,
       "spearman_eo_vs_indemnity_usd": float(spearmanr(both.eo_value_weighted_damage_fraction * both.eo_labeled_baseline_value_usd, both.indemnity_oct2024).correlation),
       "scale_k_eo_to_d_rma_liability_weighted": k,
       "state_citrus_liability_2025_usd": float(cty.liability.sum()), "state_citrus_oct2024_indemnity_usd": float(cty.indemnity_oct2024.sum()),
       "state_loss_cost": float(cty.indemnity_oct2024.sum() / cty.liability.sum()),
       "eo_counties_without_rma_2025_citrus_cells": sorted(m.loc[m._merge == "left_only", "key"].tolist()),
       "note": "d_rma_implied assumes a county-uniform damage fraction across insured units and relates to the insurance reference value (B finding: liability > realized value), so it is an upper-side proxy for production-value loss fraction. EO fraction keeps only its relative information; its old absolute level (NASS 20%) is not used."}
both[["key", "eo_labeled_parcels", "eo_labeled_baseline_value_usd", "eo_value_weighted_damage_fraction", "liability", "indemnity_oct2024", "loss_cost", "censor_c", "d_rma_implied"]].assign(eo_rescaled_to_rma=lambda d: k * d.eo_value_weighted_damage_fraction).sort_values("liability", ascending=False).to_csv(HERE / "milton_county_eo_vs_rma_implied_d.csv", index=False)
json.dump(out, open(HERE / "milton_eo_vs_rma_summary.json", "w"), indent=2)
print(json.dumps(out, indent=1)); print(pd.read_csv(HERE / "milton_county_eo_vs_rma_implied_d.csv").round(3).to_string(index=False))
