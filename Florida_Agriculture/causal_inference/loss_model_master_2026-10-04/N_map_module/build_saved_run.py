#!/usr/bin/env python3
"""Build the county x month saved run for the Crop Viewer from the leave-one-year-out predictions of the censored RMA model.
Usage: build_saved_run.py --model E2_day --pred ../C_censored_rma/pilot_v5/predictions_v5.csv.gz --run censored_rma_v5
Outputs runs/<run>/index.json and runs/<run>/county_loss_<YYYY-MM>.json (schema geospatial-loss-aggregation/v1 + extra fields)."""
import argparse, json, hashlib, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; M = HERE.parent
ap = argparse.ArgumentParser(); ap.add_argument("--model", default="E2_day"); ap.add_argument("--pred", required=True); ap.add_argument("--run", required=True); ap.add_argument("--min_months_total_usd", type=float, default=0.0); ap.add_argument("--sigma", type=float, default=None); a = ap.parse_args()
kappa = json.load(open(M / "M_scale_conversion/kappa_summary.json"))["recommended_kappa"]
P = pd.read_csv(a.pred, low_memory=False, dtype={"county_code": str}); lc = f"lc_{a.model}"; assert lc in P.columns
names = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str})[["county_code", "county"]].drop_duplicates().set_index("county_code").county
V = pd.read_csv(M / "A_county_citrus_anchor/county_orange_baseline_observed_2023_24.csv")[["county", "all_citrus_value_on_tree_usd", "value_phd_equiv_usd"]]
V["key"] = V.county.str.replace(" ", ""); Vmap = V.set_index("key").all_citrus_value_on_tree_usd.to_dict()
VG = pd.read_csv(M / "P_county_value_noncitrus/county_group_value_2022.csv", dtype={"county_code": str}).set_index("county_code")
GROUPS_V = ["citrus", "vegetable", "other_fruit", "sugarcane", "peanut", "cotton", "grain_oilseed", "tobacco"]
LCOLS = sorted(c for c in P.columns if c.startswith("L_cov_")); LEV = np.array([float(c.split("_")[-1]) for c in LCOLS])
def lc_of(d, W): return (W * np.maximum(0, d[:, None] - (1 - LEV)) / LEV).sum(1)
MIN_INSURED_SHARE = 0.2
def prod_by_group(cc, g):
    out = {}
    for gg, gx in g.groupby("group"):
        v = float(VG.loc[cc, gg]) if (cc in VG.index and pd.notna(VG.loc[cc, gg])) else None
        L = float(gx.liability.sum()); share = (L / v) if v else None
        out[gg] = {"usd": (float(np.average(gx.d_central, weights=gx.liability)) / kappa["value"] * v) if (v and share >= MIN_INSURED_SHARE) else None, "value_usd": v, "insured_share": share}
    return out
def prod_total(cc, g):
    vals = [x["usd"] for x in prod_by_group(cc, g).values() if x["usd"] is not None]; return float(sum(vals)) if vals else None
out_dir = HERE / "runs" / a.run; out_dir.mkdir(parents=True, exist_ok=True); index = []
P["pred_usd"] = P[lc] * P.liability
# approximate interval: d* = mu +- 1.2816 sigma pushed through the mixture; mu recovered from lc by inversion is costly -> use sigma from the model summary and the LOYO lc as central, bounds via d_central +- 1.2816*sigma
sigma = a.sigma if a.sigma else (json.load(open(M / "C_censored_rma/pilot_v5/summary_v5.json"))["full_fit_E2_day"]["sigma"] if a.model == "E2_day" else 0.15)
W = P[LCOLS].values / P.liability.values[:, None]
def invert(W, lcv):
    lo, hi = np.zeros(len(lcv)), np.ones(len(lcv))
    for _ in range(50):
        mid = (lo + hi) / 2; f = lc_of(mid, W); hi = np.where(f >= lcv, mid, hi); lo = np.where(f < lcv, mid, lo)
    return (lo + hi) / 2
P["d_central"] = invert(W, np.clip(P[lc].values, 0, 0.999)); P["lc_lo"] = lc_of(np.clip(P.d_central.values - 1.2816 * sigma, 0, 1), W); P["lc_hi"] = lc_of(np.clip(P.d_central.values + 1.2816 * sigma, 0, 1), W)
for ym, d in P.groupby("loss_ym"):
    if d.pred_usd.sum() < a.min_months_total_usd: continue
    groups = []
    for cc, g in d.groupby("county_code"):
        L = g.liability.sum(); name = names.get(cc, cc); key = str(name).replace(" ", "").replace(".", "")
        d_rma = float(np.average(g.d_central, weights=g.liability)); cit = g[g.group == "citrus"]
        d_prod = d_rma / kappa["value"]; v_cit = Vmap.get(key)
        groups.append({"county": name, "county_code": cc, "liability_usd": float(L), "cells": int(len(g)), "crop_groups": sorted(g.group.unique().tolist()),
                       "estimated_loss_usd": {"lower": float((g.lc_lo * g.liability).sum()), "central": float(g.pred_usd.sum()), "upper": float((g.lc_hi * g.liability).sum())},
                       "scale": "insurance-equivalent expected indemnity (RMA loss cost x annual liability)",
                       "damage_fraction_insurance_scale": d_rma, "damage_fraction_production_scale": d_prod,
                       "damage_fraction_production_scale_ci": [d_rma / kappa["ci95"][1], d_rma / kappa["ci95"][0]],
                       "citrus_production_scale_loss_usd": (float(np.average(cit.d_central, weights=cit.liability)) / kappa["value"] * v_cit) if (len(cit) and v_cit) else None,
                       "production_scale_loss_usd_by_group": prod_by_group(cc, g), "production_scale_loss_usd_total": prod_total(cc, g), "production_scale_gate": "group value used only when county insured liability >= 20% of the group's census value (insured_share); otherwise null",
                       "value_source": "citrus FCS on-tree; vegetable/fruit Census 2022 county sales; field crops residual split by liability (P)",
                       "observed_weather_cause_indemnity_usd": float(g.I_weather.sum()), "storm_month": bool(g.storm_month.any()),
                       "max_hurdat_dose_p90_ms": float(g.w_h_p90.max()) if "w_h_p90" in g else None})
    payload = {"schema_version": "geospatial-loss-aggregation/v1", "group_by": "county", "unit": "USD", "loss_month": ym, "model": a.model, "run": a.run, "kappa": kappa,
               "note": "Leave-one-year-out prediction (the model never saw this calendar year). Central = expected indemnity under the coverage-level deductible mixture; lower/upper = d +- 1.28 sigma pushed through the mixture, an operational range not a calibrated interval. Observed indemnity is shown for transparency.",
               "groups": groups, "state_total_central_usd": float(d.pred_usd.sum()), "state_total_observed_usd": float(d.I_weather.sum())}
    (out_dir / f"county_loss_{ym}.json").write_text(json.dumps(payload))
    index.append({"loss_month": ym, "counties": len(groups), "central_usd": payload["state_total_central_usd"], "observed_usd": payload["state_total_observed_usd"], "storm_month": bool(d.storm_month.any())})
idx = {"run": a.run, "model": a.model, "kappa": kappa, "months": sorted(index, key=lambda r: r["loss_month"]), "source_predictions_sha256": hashlib.sha256(Path(a.pred).read_bytes()).hexdigest(),
       "warning": "Research model, county x month, insurance-equivalent scale. Not an observed loss map. Florida only."}
(out_dir / "index.json").write_text(json.dumps(idx, indent=1)); print("months:", len(index), "run dir:", out_dir)
