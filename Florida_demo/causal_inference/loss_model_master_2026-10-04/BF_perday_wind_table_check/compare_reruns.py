"""Every manuscript number that reads the hurricane daily table, in three columns: published (the result files of the research folders), control (the same scripts rerun today on the
deployed table, mirror_control/) and perday (rerun on the per-day best-track table, mirror/). Writes rerun_comparison.json and rerun_comparison.md."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; SRC = {"published": M, "control": HERE / "mirror_control", "perday": HERE / "mirror", "passrain": HERE / "mirror_passrain", "prevrain": HERE / "mirror_prevrain", "prevrise": HERE / "mirror_prevrise"}   # passrain, prevrain: build_passrain_table.py (2026-12-09)
SRC = {k: v for k, v in SRC.items() if v.exists()}
def J(base, rel):
    f = base / rel; return json.load(open(f)) if f.exists() else None
def get(d, path):
    for k in path.split("|"):
        if d is None: return None
        d = d[int(k)] if isinstance(d, list) else d.get(k)
    return d
rows = []
def add(section, name, rel, path, fmt=None, paper=""):
    v = {}
    for tag, base in SRC.items():
        x = get(J(base, rel), path) if not callable(path) else (lambda d: path(d) if d is not None else None)(J(base, rel)); v[tag] = fmt(x) if (fmt and x is not None) else x
    rows.append({"section": section, "quantity": name, "paper": paper, **v})
pct = lambda x: f"{100 * x:.1f}%"
# ---- hazard index: detection and form
add("H index", "AUC of wind alone, cyclone county-days", "AM_hazard_H/single_factor_auc.json", "wind", paper="0.980 (Methods, Table H)")
add("H index", "AUC of rain alone, cyclone county-days", "AM_hazard_H/single_factor_auc.json", "rain", paper="0.871 (Methods, Table H)")
for key, lab, pp in (("W_p2_w0fit", "exponent 2, fitted w0", "0.978, 0.689"), ("W_p3_w0fit", "exponent 3, fitted w0", "0.980, 0.689"), ("W_p1_w0fit", "exponent 1, fitted w0", "0.871, 0.689"), ("W_p2_w0_18", "exponent 2, w0 = 18", "0.864")):
    add("H index", f"wind-only form, {lab}: AUC, UF/IFAS order, left-out-year Spearman", "AM_hazard_H/fit_H_windonly_shapes.json", lambda d, key=key: (d[key]["stormevents_TC_auc_H"], d[key]["ufifas_concord_H"], d[key]["rma_loyo"]["storm_spearman"]), paper=pp + " (Table H)")
add("H index", "adopted form with rain multiplier: AUC, UF/IFAS order, left-out-year Spearman", "AM_hazard_H/fit_H_extra_results.json", lambda d: (d["H4b_pressure_w0_free0"]["stormevents_TC_auc_H"], d["H4b_pressure_w0_free0"]["ufifas_concord_H"], d["H4b_pressure_w0_free0"]["rma_loyo"]["storm_spearman"]), paper="0.98 (abstract, Results, Fig. 4a), 0.704, 0.397 (Table H)")
def eight(d1, d2):
    f = {**d1, **d2}; return {k: (v["stormevents_TC_auc_H"], v["ufifas_concord_H"]) for k, v in f.items()}
forms = {}
for tag, base in SRC.items():
    a, b = J(base, "AM_hazard_H/fit_H_results.json"), J(base, "AM_hazard_H/fit_H_extra_results.json"); forms[tag] = eight(a, b) if a and b else None
rows.append({"section": "H index", "quantity": "rank of the adopted form among the eight forms: by AUC, by UF/IFAS order", "paper": "best on both (Results)",
             **{t: (None if f is None else (1 + sum(v[0] > f["H4b_pressure_w0_free0"][0] for v in f.values()), 1 + sum(v[1] > f["H4b_pressure_w0_free0"][1] for v in f.values()))) for t, f in forms.items()}})
# ---- tiers and case day
T = "BF_extra/tier_and_case.json"
for tier, pp in (("baseline", "16%"), ("elevated", ""), ("likely", ""), ("severe", "81%, 66%")):
    add("tiers", f"{tier}: county-months, share with insured loss, share above $100k", T, lambda d, tier=tier: (d["tier_table"][tier]["n"], d["tier_table"][tier]["p_claim"], d["tier_table"][tier]["p_claim_gt100k"]), paper=pp)
add("tiers", "quantiles of monthly maximum H, county-months with wind >= 17.5 m/s: n, p50, p75, p90", T, lambda d: tuple(d["H_month_max_quantiles_wind_ge_17.5"].values()), paper="boundaries 1, 2, 4")
add("case day", "DeSoto 2022-09-28: H, citrus S_g, citrus P_g", T, lambda d: (d["case_day_2022-09-28"]["DeSoto"]["H_day"], d["case_day_2022-09-28"]["DeSoto"]["citrus"]["expected_loss_fraction_insurance_scale"], d["case_day_2022-09-28"]["DeSoto"]["citrus"]["claim_probability"]), paper="27.9, 83%, 98%")
add("case day", "Jackson 2022-09-28: H", T, lambda d: d["case_day_2022-09-28"]["Jackson"]["H_day"], paper="0.20")
# ---- records outside the insurance data
P = "AN_assessment/production_record_checks_2026-11-12.json"; O = "BE_review_checks/check_outside_intervals.json"
add("outside records", "NASS citrus, pairs within season: share, pairs", P, lambda d: (d["citrus"]["five_season_rule"]["within_season_pairs"]["share"], d["citrus"]["five_season_rule"]["within_season_pairs"]["pairs"]), paper="68% of 493")
add("outside records", "NASS citrus, 95% interval", O, "citrus_within_season|ci95_county_bootstrap", paper="59 to 76%")
add("outside records", "NASS citrus, five seasons: season, max county wind", P, lambda d: d["citrus"]["five_season_rule"]["seasons"], paper="five seasons")
add("outside records", "NASS citrus by season: model share", P, lambda d: {k: v["model"] for k, v in d["citrus"]["five_season_rule"]["by_season"].items()}, paper="Ian season 82% (Supp. Table 1)")
add("outside records", "NASS citrus, insurance records on the same pairs", P, lambda d: d["citrus"]["five_season_rule"]["by_season"]["all_five"]["insurance"], paper="75%")
add("outside records", "NASS citrus, shortfall of top and bottom third of predicted loss", P, lambda d: (d["citrus"]["five_season_rule"]["by_season"]["all_five"]["terciles"]["high"], d["citrus"]["five_season_rule"]["by_season"]["all_five"]["terciles"]["low"]), paper="48%, 15%")
add("outside records", "UF/IFAS, pairs within storm: share, pairs", P, lambda d: (d["ufifas_within_storm"]["all_five"]["share"], d["ufifas_within_storm"]["all_five"]["pairs"]), paper="69% of 5,536")
add("outside records", "UF/IFAS, 95% interval", O, "ufifas_within_storm|ci95_county_bootstrap", paper="64 to 73%")
add("outside records", "UF/IFAS by storm", P, lambda d: {k: v["share"] for k, v in d["ufifas_within_storm"].items() if k != "all_five"}, paper="Idalia 58% to Milton 76%")
# ---- payout probability
K = "AN_assessment/kappa_claim.json"; B = "BE_review_checks/check_loyo_brier.json"
add("payout", "k_g", K, "kappa_claim", paper="Supp. parameter table"); add("payout", "b_g", K, "baseline_claim_prob", paper="Supp. parameter table")
add("payout", "storm county-months with H >= 1: n, Brier, Brier of the frequency", K, lambda d: (d["loyo_storm_months_H_ge_1"]["n"], d["loyo_storm_months_H_ge_1"]["brier"], d["loyo_storm_months_H_ge_1"]["brier_climatology"]), paper="1,660, 0.177, 0.224")
add("H index", "ponding, wet hours as multipliers beside rain: left-out-year Spearman", "AM_hazard_H/fit_H_remaining.json", lambda d: {k: v["rma_loyo"]["storm_spearman"] for k, v in d.items() if isinstance(v, dict) and "rma_loyo" in v}, paper="0.381, 0.378 (Table H)")
add("payout", "largest gap between predicted and observed in ten groups", K, lambda d: round(max(abs(r["pred"] - r["obs"]) for r in d["loyo_storm_months_H_ge_1"]["calibration_deciles"]), 3), paper="within 8 points")
add("payout", "every parameter held out: n, Brier, Brier of the frequency of other years", B, lambda d: (d["payout_probability"]["n_rows_scored"], d["payout_probability"]["brier_fully_held_out"], d["payout_probability"]["brier_frequency_from_other_years"]), paper="0.175, 0.227")
add("payout", "left-out-year ratio of totals and Spearman (panel only, must not move)", B, lambda d: (d["pooled_ratio"], d["storm_spearman"]), paper="1.02, 0.40")
add("payout", "design effect on payout and model-implied effect", "AN_assessment/did_claim.json", lambda d: (d["check1_ATT"]["T_H"][0], d["check4_model_implied_ATT"]["T_H"][0], d["check4_inside"]), paper="model +0.31 inside the design interval")
# ---- dollars
D = "BD_dollar_freeze_dryheat_test/paper_table.json"
add("dollars", "hurricane column: units above $100k, within 10x, 5x, 2x, median ratio", D, lambda d: (d["hurricane"]["n_obs_gt_100k"], round(d["hurricane"]["within_10x"][1], 3), round(d["hurricane"]["within_5x"][1], 3), round(d["hurricane"]["within_2x"][1], 3), round(d["hurricane"]["median_ratio"], 3)), paper="215, 92%, 80%, 40%, 0.75")
add("dollars", "hurricane column: units at elevated or above, share with payout, ratio of totals", D, lambda d: (d["hurricane"]["n_elevated_or_above"], round(d["hurricane"]["share_elevated_with_recorded_payout"], 3), round(d["hurricane"]["ratio_of_totals_elevated"], 3)), paper="1,188, 28%, 0.92")
json.dump(rows, open(HERE / "rerun_comparison.json", "w"), indent=1, default=str)
LAB = {"published": "published files", "control": "control (deployed table, rerun)", "perday": "per-day wind, rain of the day", "passrain": "per-day wind, largest rain of the day and both neighbours", "prevrain": "per-day wind, larger rain of the day and the day before", "prevrise": "per-day wind, day-before rain only while the wind is rising or at its peak"}
md = ["| section | quantity | in the paper | " + " | ".join(LAB[k] for k in SRC) + " |", "|---|---|---|" + "---|" * len(SRC)] + [f"| {r['section']} | {r['quantity']} | {r['paper']} | " + " | ".join(str(r[k]) for k in SRC) + " |" for r in rows]
(HERE / "rerun_comparison.md").write_text("\n".join(md) + "\n"); print("\n".join(md))
