"""County loss layers and assessments for the three hazard lines (hurricane, freeze, drought and heat).

Reads the fitted parameters of loss_model_master_2026-10-04 and the daily county values of the County_Daily_* modules,
and returns county x crop-group loss fractions, claim probabilities and, on request, dollars.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


_ROOT = Path(__file__).resolve().parent.parent


# --- County x month results of the censored-RMA model (loss_model_master_2026-10-04/N_map_module), the retrospective comparison in assess_storm_risk. ---
_CENSORED_RMA_RUNS_DIR = _ROOT / "Florida_Agriculture" / "causal_inference" / "loss_model_master_2026-10-04" / "N_map_module" / "runs"


def load_censored_rma_month(run: str, month: str) -> Dict[str, Any]:
    """County x month saved result of the censored RMA damage model (leave-one-year-out prediction)."""
    import re
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", run) or not re.fullmatch(r"\d{4}-\d{2}", month):
        raise ValueError("invalid run or month")
    path = _CENSORED_RMA_RUNS_DIR / run / f"county_loss_{month}.json"
    if not path.exists():
        raise ValueError(f"no saved county result for {run} {month}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        "schema_version": "saved-geospatial-loss-map/v2",
        "run": f"{run}:{month}",
        "event": f"County x month censored RMA model, {month}",
        "event_date": f"{month}-01",
        "status": "research_leave_one_year_out",
        "warning": (
            "Insurance-equivalent expected indemnity from the censored RMA damage model (leave-one-year-out). "
            "Not observed loss; not the UF/IFAS screening map. Production-scale fraction = insurance-scale / kappa "
            f"{payload.get('kappa', {}).get('value')}."
        ),
        "record_count": 0,
        "valued_record_count": 0,
        "estimated_loss_usd": {"central": payload.get("state_total_central_usd")},
        "reporting_records": [],
        "aggregation": {k: payload[k] for k in ("schema_version", "group_by", "unit", "groups")},
        "parcel_detail_mode": "none",
        "limitations": [payload.get("note", "")],
        "loss_month": month,
        "model": payload.get("model"),
        "kappa": payload.get("kappa"),
        "state_total_observed_usd": payload.get("state_total_observed_usd"),
    }


# --- Hurricane loss index S_storm, county x crop-group x day (loss_model_master_2026-10-04/AH_new_S). Append-only; remove this block to unplug. ---
_STORM_INDEX_DIR = _ROOT / "Florida_Agriculture" / "causal_inference" / "loss_model_master_2026-10-04"
_STORM_INDEX_CACHE: Dict[str, Any] = {}
_STORM_INDEX_KAPPA = {"value": 1.65, "ci95": [1.36, 2.0]}
_STORM_INDEX_MIN_INSURED_SHARE = 0.2


def _storm_index_data() -> Dict[str, Any]:
    if _STORM_INDEX_CACHE:
        return _STORM_INDEX_CACHE
    import numpy as np
    import pandas as pd
    z = np.load(_STORM_INDEX_DIR / "AH_new_S" / "daily_S_storm_2004_2024.npz", allow_pickle=True)
    dates = [str(d) for d in z["dates"]]
    names = {f["properties"]["COUNTY"]: f["properties"]["NAME"] for f in json.loads((_ROOT / "web" / "data" / "fl_counties.geojson").read_text(encoding="utf-8"))["features"]}
    vg = pd.read_csv(_STORM_INDEX_DIR / "P_county_value_noncitrus" / "county_group_value_2022.csv", dtype={"county_code": str}).set_index("county_code")
    panel = pd.read_csv(_STORM_INDEX_DIR / "AB_did_causal" / "panel_FL_county_group_month.csv.gz", dtype={"county_code": str}, usecols=["county_code", "group", "year", "liability"])
    panel["county_code"] = panel.county_code.str.zfill(3)
    liab = panel.groupby(["county_code", "year", "group"]).liability.mean()   # annual liability is repeated on every month row
    wells = pd.read_csv(_STORM_INDEX_DIR / "AD_usgs_wells" / "county_month_well_anomaly.csv", dtype={"county_cd": str})
    wells["county_cd"] = wells.county_cd.str.zfill(3)
    _STORM_INDEX_CACHE.update({"dates": dates, "didx": {d: i for i, d in enumerate(dates)}, "counties": [str(c) for c in z["counties"]], "groups": [str(g) for g in z["groups"]],
                               "S": z["S"], "w": z["w_day"], "r_t": z["r_t"], "wind_rule": str(z["wind_rule"]) if "wind_rule" in z.files else "", "names": names, "vg": vg, "liab": liab,
                               "wells": {(r.county_cd, r.ym): (float(r.wt_z), int(r.n_sites)) for r in wells.itertuples()}})
    return _STORM_INDEX_CACHE


def _grown_groups(cc: str, name: str, year: int, D: Dict[str, Any], groups) -> list:
    """Crop groups grown in a county: mapped FSAID acreage of at least County_Group_Presence.MIN_ACRES, or RMA liability that year."""
    from Agents.County_Group_Presence import group_acres, MIN_ACRES, county_key
    acres = group_acres().get(county_key(name), {})
    return [g for g in groups if acres.get(g, 0.0) >= MIN_ACRES or (cc, year, g) in D["liab"].index]


def load_storm_index_day(day: str) -> Dict[str, Any]:
    """County x crop-group hurricane loss index S_storm: the largest daily S over the 30 days that end on the date. Raises County_Daily_Index.NotCached when days of the window are not computed yet."""
    import re
    import numpy as np
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("invalid date; use YYYY-MM-DD")
    D = _storm_index_data()
    from Agents import County_Daily_Index as CDI
    recs = CDI.window_values(day)   # the 30 days that end on this date; raises NotCached when a day has not been computed yet
    year = min(int(day[:4]), 2024); month = day[:7]; kappa = _STORM_INDEX_KAPPA["value"]; lo_k, hi_k = _STORM_INDEX_KAPPA["ci95"]
    S_win = np.stack([r["S"] for r in recs]); W_win = np.stack([r["w"] for r in recs]); R_win = np.stack([r["r_t"] for r in recs]); dates_win = [r["date"] for r in recs]
    groups_out = []
    for ci, cc in enumerate(D["counties"]):
        win = S_win[:, ci, :].astype(float); s = win.max(axis=0)   # the unit of the model is the county-month: largest daily S over the 30 days to this date
        tp = int(win.max(axis=1).argmax()); w = float(W_win[tp, ci]); rt = float(R_win[tp, ci]); peak_day = dates_win[tp]
        present = [g for gi, g in enumerate(D["groups"]) if ((cc, year, g) in D["liab"].index) or (cc in D["vg"].index and g in D["vg"].columns and D["vg"].loc[cc, g] == D["vg"].loc[cc, g] and float(D["vg"].loc[cc, g]) > 0)]
        by_group = {g: round(float(s[D["groups"].index(g)]), 4) for g in present}
        vals, weights, usd_c, usd_lo, usd_hi, gated = {}, {}, 0.0, 0.0, 0.0, {}
        for gi, g in enumerate(D["groups"]):
            v = D["vg"].loc[cc, g] if (cc in D["vg"].index and g in D["vg"].columns) else None
            v = float(v) if v is not None and v == v else None
            L = float(D["liab"].get((cc, year, g), 0.0))
            if v and v > 0:
                vals[g] = v; share = L / v
                gated[g] = {"value_usd": v, "insured_share": round(share, 3), "usd": (round(s[gi] / kappa * v) if share >= _STORM_INDEX_MIN_INSURED_SHARE else None)}
                if share >= _STORM_INDEX_MIN_INSURED_SHARE:
                    usd_c += s[gi] / kappa * v; usd_lo += s[gi] / hi_k * v; usd_hi += s[gi] / lo_k * v
            if L > 0:
                weights[g] = L
        if vals:
            S_c = float(sum(s[D["groups"].index(g)] * v for g, v in vals.items()) / sum(vals.values())); weighting = "FSAID/Census expected season value by crop group"
        elif weights:
            S_c = float(sum(s[D["groups"].index(g)] * L for g, L in weights.items()) / sum(weights.values())); weighting = "RMA liability by crop group (no value table)"
        else:
            S_c = float(max(by_group.values())) if by_group else 0.0; weighting = "max over crop groups present (no weights)"
        well = D["wells"].get((cc, month))
        dom = (max(by_group, key=by_group.get) if by_group and max(by_group.values()) > 0 else None)
        groups_out.append({"county": D["names"].get(cc, cc), "county_code": cc, "crop_groups": [g for g in D["groups"] if (cc, year, g) in D["liab"].index],
                           "estimated_loss_usd": {"lower": float(usd_lo), "central": float(usd_c), "upper": float(usd_hi)},
                           "scale": "production-scale expected loss of expected season value: S/kappa x crop-group value, groups with insured share >= 0.2 only",
                           "storm_index": {"S_insurance_scale": round(S_c, 4), "S_production_scale": round(S_c / kappa, 4), "by_group_insurance_scale": by_group, "by_group_all_insurance_scale": {g: round(float(s[gi]), 4) for gi, g in enumerate(D["groups"])}, "groups_grown": _grown_groups(cc, D["names"].get(cc, cc), year, D, D["groups"]), "weighting": weighting, "dominant_group": dom,
                                           "wind_ms": round(w, 1), "rain_z": round(rt, 2), "peak_day": peak_day, "well_water_table_z": (round(well[0], 2) if well else None), "well_sites": (well[1] if well else None)},
                           "production_scale_loss_usd_by_group": gated})
    total = float(sum(g["estimated_loss_usd"]["central"] for g in groups_out))
    return {"schema_version": "saved-geospatial-loss-map/v2", "run": f"storm_index_v2:{day}", "event": f"Hurricane loss index S_storm, {day}", "event_date": day, "status": "research_daily_index",
            "warning": ("S_storm = 1 - exp(-theta_g phi_g^gamma R(w) e^{a r}); expected insurance-scale loss fraction of expected season value, the largest daily value over the 30 days that end on this date; divide by kappa for production scale. "
                        "Wind: HURDAT county p90 of the day's storm field where a storm is over the county, else ERA5 gust/1.3. Not observed loss; hurricane-only; non-cyclone excess moisture and freeze are out of scope."),
            "record_count": 0, "valued_record_count": 0, "estimated_loss_usd": {"central": total}, "reporting_records": [],
            "aggregation": {"schema_version": "storm-index/v2", "group_by": "county", "unit": "county x 30-day window", "groups": groups_out},
            "parcel_detail_mode": "none", "limitations": ["2004-2024 from the precomputed research table; other dates computed once from HURDAT2/HRRR/ERA5 wind and AORC/gridMET/NBM rain and cached", "county S is standing-value weighted across crop groups; parcel value = S of its crop group",
                                                           "well water-table anomaly is a monthly observation overlay (15 counties), not part of S"],
            "loss_month": day, "index_mode": True, "color_metric": "S_insurance_scale", "kappa": _STORM_INDEX_KAPPA, "wind_rule": D["wind_rule"], "date_range": [recs[0]["date"], recs[-1]["date"]], "window_days": len(recs), "peak_rule": "largest daily S in the window"}


# --- Storm assessment: H gate -> S_g / P_g -> dollars (loss_model_master_2026-10-04/AN_assessment). Append-only; remove this block to unplug. ---
_H_TIERS = [(4.0, "severe", "81% of county-months at this level had insured weather losses, 63% above $100k"),
            (2.0, "likely", "about half of county-months at this level had insured weather losses"),
            (1.0, "elevated", "33% of county-months at this level had insured weather losses, vs 16% with no storm"),
            (0.0, "baseline", "no different from months without a storm (16% background claim rate)")]


def _storm_assessment_data() -> Dict[str, Any]:
    D = _storm_index_data()
    if "H" not in D:
        import numpy as np
        zh = np.load(_STORM_INDEX_DIR / "AH_new_S" / "daily_H_hazard_2004_2024.npz", allow_pickle=True)
        fr = json.loads((_STORM_INDEX_DIR / "AH_new_S" / "final_results.json").read_text(encoding="utf-8"))
        D["H"] = zh["H"]; D["params"] = fr["final_params"]; D["claim"] = fr["claim_layer_v21"]
        D["phen"] = __import__("pandas").read_csv(_STORM_INDEX_DIR / "C_censored_rma" / "pilot_v5" / "phenology_daily.csv")
        D["name_to_code"] = {v.lower().replace(" ", "").replace(".", ""): k for k, v in D["names"].items()}
        # Liability and coverage-level shares of the insured units active in each county x crop group x month (2004-01..2024-12),
        # from the unit table the loss model was fitted on (AN_assessment/build_coverage_shares_county_group_month.py, 2026-11-17).
        # The former county x year table held stick-breaking fractions, not shares, and overstated the loss cost.
        W = __import__("pandas").read_csv(_STORM_INDEX_DIR / "AN_assessment" / "coverage_shares_county_group_month.csv.gz", dtype={"county_code": str}); W["county_code"] = W.county_code.str.zfill(3)
        D["cov_cols"] = [c for c in W.columns if c.startswith("share_")]; D["cov_levels"] = np.array([float(c.split("_")[-1]) for c in D["cov_cols"]])
        _vals = W[D["cov_cols"]].values.astype(float); _L = W.liability.values.astype(float)
        D["liab_month"] = {(cc_, g_, ym_): (float(_L[i]), _vals[i]) for i, (cc_, g_, ym_) in enumerate(zip(W.county_code, W.group, W.loss_ym))}
    return D


_GH_X, _GH_W = None, None
_LATENT_SIGMA = 0.2017   # U1_final fitted latent damage spread (summary_U1_final.json); within-county farm heterogeneity around the county mean


def _liab_shares(D: Dict[str, Any], cc: str, g: str, ym: str):
    """Liability (US$) and coverage-level shares of the insured units of crop group g active in county cc in month ym (YYYY-MM).
    Months after the unit table (2024-12) use the same month of 2024. (0.0, None) when the group had no insured unit that month."""
    rec = D["liab_month"].get((cc, g, ym))
    if rec is None and ym > "2024-12":
        rec = D["liab_month"].get((cc, g, "2024-" + ym[5:7]))
    return rec if rec is not None else (0.0, None)


def _lc_of_d(d: float, weights, levels) -> float:
    """Expected RMA loss cost when farm-level damage is distributed N(d, sigma^2) (clipped to [0,1]) around the county mean d,
    under the county's coverage-level mixture (deductible 1-c, payout (d-(1-c))/c). LC is convex, so LC(mean d) would understate
    payouts whenever the county mean sits below the deductible; the expectation is the same device as the U1 model (Gauss-Hermite, 40 points)."""
    import numpy as np
    global _GH_X, _GH_W
    if _GH_X is None:
        x, w_ = np.polynomial.hermite.hermgauss(40); _GH_X, _GH_W = x * np.sqrt(2.0), w_ / np.sqrt(np.pi)
    w = np.nan_to_num(weights); w = w / w.sum() if w.sum() > 0 else np.full(len(levels), 1 / len(levels))
    dd = np.clip(d + _LATENT_SIGMA * _GH_X, 0.0, 1.0)[:, None]
    return float(np.sum(_GH_W[:, None] * w[None, :] * np.maximum(0.0, dd - (1 - levels)[None, :]) / levels[None, :]))


def assess_storm_risk(county: str, day: str, window_days: int = 30) -> Dict[str, Any]:
    """One county, one day: weather-only hazard H (the date and the largest value over the `window_days` days that end on it, 30 by default: the model's unit is the county-month),
    risk tier, per-crop-group S_g, claim probability P_g, expected loss fraction P_g*S_g, insurance-equivalent and production-scale dollars, retrospective RMA comparison when available.
    Days outside the 2004-2024 research table are computed once from the live inputs and cached (Agents/County_Daily_Index.py)."""
    import re
    import numpy as np
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("invalid date; use YYYY-MM-DD")
    if day < "2004-01-01":
        raise ValueError(f"{day} is outside the supported range: hurricane crop-loss assessments start on 2004-01-01")
    D = _storm_assessment_data()
    cc = county.zfill(3) if county.isdigit() else D["name_to_code"].get(county.lower().replace(" county", "").replace(" ", "").replace(".", ""))
    if cc is None or cc not in D["counties"]:
        raise ValueError(f"unknown county: {county}")
    from Agents import County_Daily_Index as CDI
    n_win = max(1, int(window_days)); CDI.ensure_window(day, n_win); recs = CDI.window_values(day, n_win)
    ci = D["counties"].index(cc); year = min(int(day[:4]), 2024); month = day[:7]
    Hs = np.array([float(r["H"][ci]) for r in recs]); H_day = float(Hs[-1]); H_win = float(Hs.max()); t_peak = int(Hs.argmax()); peak_date = recs[t_peak]["date"]
    tier = next((name, note) for thr, name, note in _H_TIERS if H_win >= thr)
    tier_day = next((name, note) for thr, name, note in _H_TIERS if H_day >= thr)      # the index and its tier belong to the date; the window serves the loss
    P_ = D["params"]; gamma = P_["gamma"]; kappa = _STORM_INDEX_KAPPA["value"]; lo_k, hi_k = _STORM_INDEX_KAPPA["ci95"]
    doy = min(int(__import__("datetime").date.fromisoformat(peak_date).strftime("%j")), 365)
    groups = []
    present = [g for g in D["groups"] if ((cc, year, g) in D["liab"].index) or (cc in D["vg"].index and g in D["vg"].columns and D["vg"].loc[cc, g] == D["vg"].loc[cc, g] and float(D["vg"].loc[cc, g]) > 0)]
    tot_ins, tot_prod, tot_prod_exp = 0.0, 0.0, 0.0
    for g in present:
        th = P_["theta"][g]; phi = float(max(D["phen"][g].values[doy - 1], 0.02)); eta = th * phi ** gamma * H_win
        S = 1 - np.exp(-eta); k = D["claim"]["kappa_claim"][g]; b = D["claim"]["baseline_claim_prob"][g]; Pc = 1 - (1 - b) * np.exp(-k * eta)
        L, wts = _liab_shares(D, cc, g, day[:7]); v = D["vg"].loc[cc, g] if (cc in D["vg"].index and g in D["vg"].columns) else None; v = float(v) if v is not None and v == v else None
        share = (L / v) if v else None
        lc = _lc_of_d(float(S), wts, D["cov_levels"]) if wts is not None else float(S) * 0.6
        ins_usd = float(lc * L) if L > 0 else None
        prod_usd = (float(S / kappa * v) if (v and share is not None and share >= _STORM_INDEX_MIN_INSURED_SHARE) else None); prod_exp = prod_usd
        conf = ("validated on all growers (NASS county production)" if g == "citrus" else "insured population ≈ all growers" if g in ("cotton", "peanut", "grain_oilseed", "tobacco") else "no detectable wind effect" if g == "sugarcane" else "validated on insured growers only; uninsured parcels are extrapolation")
        groups.append({"group": g, "phenology_weight": round(phi, 3), "expected_loss_fraction_insurance_scale": round(float(S), 4), "S_production_scale": round(float(S / kappa), 4), "claim_probability": round(float(Pc), 3), "liability_usd": L, "standing_value_usd": v, "insured_share": (round(share, 3) if share is not None else None),
                       "expected_insurance_equivalent_usd": ins_usd, "loss_cost_of_S": round(lc, 4), "expected_production_loss_usd": prod_exp, "confidence": conf})
        tot_ins += ins_usd or 0.0; tot_prod += prod_usd or 0.0; tot_prod_exp += prod_exp or 0.0
    well = D["wells"].get((cc, month)); retro = None
    try:
        payload = load_censored_rma_month("censored_rma_v6", month); grp = next((x for x in payload["aggregation"]["groups"] if x["county_code"] == cc), None)
        if grp: retro = {"month": month, "u1_expected_indemnity_usd": grp["estimated_loss_usd"]["central"], "observed_weather_cause_indemnity_usd": grp.get("observed_weather_cause_indemnity_usd"), "note": "retrospective county x month censored-RMA model (leave-one-year-out) and observed RMA payout, for comparison"}
    except Exception:
        retro = None
    name = D["names"].get(cc, cc)
    if tier[0] == "baseline":
        summary = f"{name} County on {day}: hazard H = {H_win:.3f} (largest in the {n_win} days to the date). This is no different from a month without a storm; no insured crop loss is expected from this weather."
    else:
        top = sorted([g for g in groups if g["expected_loss_fraction_insurance_scale"] > 0], key=lambda g: -g["expected_loss_fraction_insurance_scale"])[:3]
        parts = "; ".join(f"{g['group']}: expected loss {100*g['expected_loss_fraction_insurance_scale']:.1f}% of expected season value, probability of an insurable loss {100*g['claim_probability']:.1f}%" for g in top)
        summary = (f"{name} County on {day}: hazard H = {H_win:.3f} ({tier[0]}; {tier[1]}). Treating this as a disaster. {parts}. "
                   f"Dollar figures are secondary (order-of-magnitude only; single county-months are within 2x of observed payouts in about 40% of cases): "
                   f"expected insurance-equivalent payout ≈ ${tot_ins/1e6:.1f}M." + (f" Retrospective check for {retro['month']}: model ${(retro['u1_expected_indemnity_usd'] or 0)/1e6:.1f}M, observed RMA ${(retro['observed_weather_cause_indemnity_usd'] or 0)/1e6:.1f}M." if retro else ""))
    return {"county": name, "county_code": cc, "date": day, "primary_output": "expected loss fraction of expected season value by crop group (insurance scale: the damage on insured units); dollars are secondary", "hazard": {"H_day": round(H_day, 3), "H_window_max": round(H_win, 3), "window_days": (0 if int(window_days) == 0 else n_win), "peak_day": peak_date, "wind_ms_day": round(float(recs[-1]["w"][ci]), 1), "rain_z_day": round(float(recs[-1]["r_t"][ci]), 2), "wind_ms_peak_day": round(float(recs[t_peak]["w"][ci]), 1), "rain_z_peak_day": round(float(recs[t_peak]["r_t"][ci]), 2), "wind_source_peak_day": recs[t_peak].get("wind_source"), "formula": f"H = ((w-{P_['w0_ms']})+/15)^2 * exp({P_['a_rain']} r~)"},
            "tier_on_date": {"level": tier_day[0], "basis": tier_day[1]},
            "tier": {"level": tier[0], "basis": tier[1], "thresholds": {"elevated": 1.0, "likely": 2.0, "severe": 4.0}},
            "crop_groups": groups, "totals": {"expected_insurance_equivalent_usd": tot_ins, "expected_production_loss_usd": tot_prod_exp, "kappa": kappa},
            "measured_water_table": ({"z": round(well[0], 2), "wells": well[1], "note": "monthly observation overlay; not part of S"} if well else None), "retrospective": retro, "summary": summary,
            "limitations": ["precomputed 2004-2024; forecast H needs the NHC track module", "S/P parameters are fitted on insured crops; see per-group confidence", "hurricane wind and rain only; freeze, drought, non-cyclone excess moisture and storm surge are out of scope"]}


# --- Degraded live path: HRRR analyses (county p90 gust / 1.3) + AORC rain with HRRR-specific S parameters, for dates outside the precomputed range. Append-only. ---
_HRRR_PARAMS: Dict[str, Any] = {}


def _live_county_inputs(day: str, window_days: int) -> Dict[str, Any]:
    """County p90 HRRR gust/1.3 and county-mean AORC rain for day +- window (UTC days). Returns {date: {cc: (w_sustained, rain_mm)}}."""
    import numpy as np
    from datetime import date, timedelta
    from rasterio.warp import reproject
    from rasterio.enums import Resampling
    from Agents.On_Demand_Weather import HrrrWindProvider, FLORIDA_BBOX
    from Agents.Daily_Rain import AorcDailyRain
    from Agents.Weather_Counties import county_domain, project_moments, summarize_moments
    features, labels, affine = county_domain(); codes = [f["properties"]["COUNTY"] for f in features]
    from Agents.Hazard_Layers import PrecipWithFallback   # AORC has no 2026 archive: fall back to gridMET precipitation
    hp, rp = HrrrWindProvider(), PrecipWithFallback(AorcDailyRain()); out = {}
    d0 = date.fromisoformat(day)
    for off in range(-window_days, window_days + 1):
        d = d0 + timedelta(days=off); rec = {}
        try:
            g = hp.fetch(d, FLORIDA_BBOX); dst = np.full(labels.shape, np.nan, dtype="float32")
            reproject(np.where(np.isfinite(g.values), g.values, np.nan).astype("float32"), dst, src_transform=g.transform, src_crs=g.crs, dst_transform=affine, dst_crs="EPSG:5070", resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
            wq = {c: (float(np.quantile(v, 0.9)) / 1.3 if (v := dst[labels == k + 1][np.isfinite(dst[labels == k + 1])]).size >= 10 else None) for k, c in enumerate(codes)}
        except Exception as exc:
            wq = {}; rec["wind_error"] = repr(exc)[:160]
        try:
            r = rp.fetch(d, FLORIDA_BBOX); num, den = project_moments(r, labels.shape, affine); means, cov, _ = summarize_moments(num, den, labels, len(features))
            rq = {c: (float(means[k + 1]) if np.isfinite(means[k + 1]) and cov[k + 1] >= 0.5 else None) for k, c in enumerate(codes)}
        except Exception as exc:
            rq = {}; rec["rain_error"] = repr(exc)[:160]
        rec["w"] = wq; rec["r"] = rq; out[str(d)] = rec
    return out


def assess_storm_risk_live(county: str, day: str, window_days: int = 2) -> Dict[str, Any]:
    """Same output contract as assess_storm_risk, computed from HRRR + AORC for any date the archives cover (2014-07-30 .. yesterday), with HRRR-specific parameters. Flagged as degraded."""
    import re
    import numpy as np
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("invalid date; use YYYY-MM-DD")
    if day < "2004-01-01":
        raise ValueError(f"{day} is outside the supported range: hurricane assessments cover 2004-01-01 to 2024-12-31 (precomputed) and later days up to yesterday (live path); nothing earlier is available")
    D = _storm_assessment_data()
    if not _HRRR_PARAMS:
        _HRRR_PARAMS.update(json.loads((_STORM_INDEX_DIR / "AH_new_S" / "hrrr_params_v21.json").read_text(encoding="utf-8")))
    cc = county.zfill(3) if county.isdigit() else D["name_to_code"].get(county.lower().replace(" county", "").replace(" ", "").replace(".", ""))
    if cc is None or cc not in D["counties"]:
        raise ValueError(f"unknown county: {county}")
    inputs = _live_county_inputs(day, window_days); HP = _HRRR_PARAMS; mu, sd = HP["r_standardization"]["mean_log1p_rmax"], HP["r_standardization"]["sd_log1p_rmax"]
    series = []
    for d, rec in sorted(inputs.items()):
        w = (rec.get("w") or {}).get(cc); r = (rec.get("r") or {}).get(cc)
        if w is None: continue
        rt = (np.log1p(r) - mu) / sd if r is not None else 0.0
        series.append((d, w, r, rt, (max(w - HP["w0_ms"], 0) / 15) ** 2 * np.exp(HP["a_rain"] * rt)))
    if not series:
        raise ValueError("HRRR/AORC inputs unavailable for this date window: " + "; ".join(dict.fromkeys(str(v.get("wind_error") or v.get("rain_error") or "") for v in inputs.values()))[:300])
    peak = max(series, key=lambda s: s[4]); H_win = float(peak[4]); day_rec = next((s for s in series if s[0] == day), peak)
    tier = next((name, note) for thr, name, note in _H_TIERS if H_win >= thr); tier_day = next((name, note) for thr, name, note in _H_TIERS if float(day_rec[4]) >= thr)
    year = min(int(day[:4]), 2024); kappa = _STORM_INDEX_KAPPA["value"]; lo_k, hi_k = _STORM_INDEX_KAPPA["ci95"]
    doy = min(int(__import__("datetime").date.fromisoformat(peak[0]).strftime("%j")), 365); gamma = HP["gamma"]
    present = [g for g in D["groups"] if ((cc, year, g) in D["liab"].index) or (cc in D["vg"].index and g in D["vg"].columns and D["vg"].loc[cc, g] == D["vg"].loc[cc, g] and float(D["vg"].loc[cc, g]) > 0)]
    groups = []; tot_ins = tot_prod = tot_prod_exp = 0.0
    for g in present:
        th = HP["theta"][g]; phi = float(max(D["phen"][g].values[doy - 1], 0.02)); eta = th * phi ** gamma * H_win
        S = 1 - np.exp(-eta); k = D["claim"]["kappa_claim"][g]; b = D["claim"]["baseline_claim_prob"][g]; Pc = 1 - (1 - b) * np.exp(-k * eta)
        L, wts = _liab_shares(D, cc, g, day[:7]); v = D["vg"].loc[cc, g] if (cc in D["vg"].index and g in D["vg"].columns) else None; v = float(v) if v is not None and v == v else None
        share = (L / v) if v else None; lc = _lc_of_d(float(S), wts, D["cov_levels"]) if wts is not None else float(S) * 0.6
        ins_usd = float(lc * L) if L > 0 else None; prod_usd = (float(S / kappa * v) if (v and share is not None and share >= _STORM_INDEX_MIN_INSURED_SHARE) else None); prod_exp = prod_usd
        groups.append({"group": g, "phenology_weight": round(phi, 3), "expected_loss_fraction_insurance_scale": round(float(S), 4), "S_production_scale": round(float(S / kappa), 4), "claim_probability": round(float(Pc), 3),
                       "liability_usd": L, "standing_value_usd": v, "insured_share": (round(share, 3) if share is not None else None), "expected_insurance_equivalent_usd": ins_usd, "loss_cost_of_S": round(lc, 4), "expected_production_loss_usd": prod_exp,
                       "confidence": "degraded: HRRR-based parameters (UF/IFAS 0.684 vs 0.703 with NHC track); " + ("validated on all growers" if g == "citrus" else "insured growers")})
        tot_ins += ins_usd or 0.0; tot_prod += prod_usd or 0.0; tot_prod_exp += prod_exp or 0.0
    name = D["names"].get(cc, cc)
    if tier[0] == "baseline":
        summary = f"{name} County on {day} (HRRR/AORC live path, degraded): hazard H = {H_win:.3f}. No different from a month without a storm; no insured crop loss is expected."
    else:
        top = sorted([g for g in groups if g["expected_loss_fraction_insurance_scale"] > 0], key=lambda g: -g["expected_loss_fraction_insurance_scale"])[:3]
        parts = "; ".join(f"{g['group']}: expected loss {100*g['expected_loss_fraction_insurance_scale']:.1f}% of expected season value, probability of an insurable loss {100*g['claim_probability']:.1f}%" for g in top)
        summary = (f"{name} County on {day} (HRRR/AORC live path, degraded — model analyses underestimate hurricane-core winds; county ranking less reliable than with an NHC track): hazard H = {H_win:.3f} ({tier[0]}). {parts}. "
                   f"Dollars are secondary: expected insurance-equivalent payout ≈ ${tot_ins/1e6:.1f}M.")
    return {"county": name, "county_code": cc, "date": day, "path": "live_hrrr_aorc_degraded", "primary_output": "expected loss fraction of expected season value by crop group; dollars secondary",
            "hazard": {"H_day": round(float(day_rec[4]), 3), "H_window_max": round(H_win, 3), "window_days": window_days, "peak_day": peak[0], "wind_ms_peak_day": round(float(peak[1]), 1), "rain_mm_peak_day": (round(float(peak[2]), 1) if peak[2] is not None else None), "formula": f"H = ((w-{HP['w0_ms']})+/15)^2 * exp({HP['a_rain']} r~), HRRR-specific parameters", "inputs": {d: {"wind_ms": round(float(s[1]), 1), "rain_mm": (round(float(s[2]), 1) if s[2] is not None else None)} for s in series for d in [s[0]]}},
            "tier_on_date": {"level": tier_day[0], "basis": tier_day[1]},
            "tier": {"level": tier[0], "basis": tier[1], "thresholds": {"elevated": 1.0, "likely": 2.0, "severe": 4.0}}, "crop_groups": groups,
            "totals": {"expected_insurance_equivalent_usd": tot_ins, "expected_production_loss_usd": tot_prod_exp, "kappa": kappa},
            "summary": summary, "limitations": ["degraded path: HRRR analyses + AORC rain (gridMET precipitation when AORC has no archive, i.e. 2026), parameters refit on 2016-2024 (AI README §4); use the NHC-track path when a storm advisory exists", "liability/value tables end 2024; later years reuse 2024", "input errors (if any): " + "; ".join(str(v.get("wind_error") or v.get("rain_error")) for v in inputs.values() if v.get("wind_error") or v.get("rain_error"))[:300]]}


# --- Freeze line (loss_model_master_2026-10-04/AO_freeze): hazard F (design-temperature exceedance) -> S_g -> claim probability -> dollars. Append-only. ---
_FREEZE_CACHE: Dict[str, Any] = {}
from Agents import Fz_Tiers as _FZ_TIERS   # thresholds and claim-frequency notes: Agents/Fz_Tiers.py
_F_TIERS = _FZ_TIERS.notes()
# Tiers are on Fz_C = F * exp(c_tcc * z_TCC / 2): the weather-only freeze hazard (cold exceedance adjusted for clear-sky radiative cooling), in degC-equivalent; Fz = Fz_C^2 is the dose in the crop layer.


def _freeze_data() -> Dict[str, Any]:
    if _FREEZE_CACHE:
        return _FREEZE_CACHE
    import numpy as np
    D = _storm_assessment_data()
    z = np.load(_STORM_INDEX_DIR / "AO_freeze" / "daily_freeze_2004_2026.npz", allow_pickle=True)
    fit = json.loads((_STORM_INDEX_DIR / "AO_freeze" / "fit_freeze_layer.json").read_text(encoding="utf-8"))
    _FREEZE_CACHE.update({"dates": [str(d) for d in z["dates"]], "didx": {str(d): i for i, d in enumerate(z["dates"])}, "counties": [str(c) for c in z["counties"]], "groups": [str(g) for g in z["groups"]], "F": z["F"], "tmin": z["tmin_cold"], "hours0": (z["hours_le0"] if "hours_le0" in z.files else None), "frac": (z["ag_frac_exposed"] if "ag_frac_exposed" in z.files else None), "mult": (z["tcc_mult"] if "tcc_mult" in z.files else None), "S": z["S"],
                          "T_design": {str(c): float(v) for c, v in zip(z["counties"], z["T_design_p05"])}, "tcc": (z["tcc"] if "tcc" in z.files else None), "params": fit["params"], "claim": fit["claim_layer"], "formula": str(z["formula"]), "base": D})
    return _FREEZE_CACHE


def assess_freeze_risk(county: str, day: str, window_days: int = 30) -> Dict[str, Any]:
    """Freeze counterpart of assess_storm_risk: Fz on the date and its largest value over the window_days days that end on it (30 by default), tier, S_g, claim probability, dollars. 2004 to March 2026 from the research table, other nights computed once and cached (Agents/County_Daily_Freeze.py)."""
    import re
    import numpy as np
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("invalid date; use YYYY-MM-DD")
    if day < "2004-01-01":
        raise ValueError(f"{day} is outside the supported range: freeze crop-loss assessments start on 2004-01-01")
    Z = _freeze_data(); D = Z["base"]
    cc = county.zfill(3) if county.isdigit() else D["name_to_code"].get(county.lower().replace(" county", "").replace(" ", "").replace(".", ""))
    if cc is None or cc not in Z["counties"]:
        raise ValueError(f"unknown county: {county}")
    from Agents import County_Daily_Freeze as CDF
    n_win = max(1, int(window_days)); CDF.ensure_window(day, n_win); recs = CDF.window_values(day, n_win)
    ci = Z["counties"].index(cc)
    Fw = np.array([float(r["F"][ci] * np.sqrt(r["mult"][ci])) for r in recs]); tp = int(np.argmax(Fw)); F_win = float(Fw[tp]); F_raw = float(recs[tp]["F"][ci]); peak_day = recs[tp]["date"]
    tmin_peak = float(recs[tp]["tmin"][ci]); hours0 = None; frac_pk = (float(recs[tp]["frac"][ci]) if recs[tp].get("frac") is not None else None)
    tier = next((name, note) for thr, name, note in _F_TIERS if F_win >= thr)
    F_day = float(Fw[-1]); tmin_day = float(recs[-1]["tmin"][ci]); tier_day = next((name, note) for thr, name, note in _F_TIERS if F_day >= thr)
    year = min(int(day[:4]), 2024); kappa = _STORM_INDEX_KAPPA["value"]; lo_k, hi_k = _STORM_INDEX_KAPPA["ci95"]; P = Z["params"]; gamma = P["gamma"]
    tcc_pk = float(recs[tp]["tcc"][ci]); tcc_mult = float(recs[tp]["mult"][ci])
    doy = min(int(__import__("datetime").date.fromisoformat(peak_day).strftime("%j")), 365)
    present = [g for g in Z["groups"] if ((cc, year, g) in D["liab"].index) or (cc in D["vg"].index and g in D["vg"].columns and D["vg"].loc[cc, g] == D["vg"].loc[cc, g] and float(D["vg"].loc[cc, g]) > 0)]
    groups = []; tot_ins = tot_prod = tot_prod_exp = 0.0
    for g in present:
        th = P["theta"][g]; phi = float(max(D["phen"][g].values[doy - 1], 0.02)); eta = th * phi ** gamma * F_win ** 2; S = 1 - np.exp(-eta)   # F_win already carries the clear-sky adjustment (Fz_C)
        k = Z["claim"]["kappa_claim"][g]; b = Z["claim"]["baseline_claim_prob"][g]; Pc = 1 - (1 - b) * np.exp(-k * eta)
        L, wts = _liab_shares(D, cc, g, day[:7]); v = D["vg"].loc[cc, g] if (cc in D["vg"].index and g in D["vg"].columns) else None; v = float(v) if v is not None and v == v else None
        share = (L / v) if v else None; lc = _lc_of_d(float(S), wts, D["cov_levels"]) if wts is not None else float(S) * 0.6
        ins_usd = float(lc * L) if L > 0 else None; prod_usd = (float(S / kappa * v) if (v and share is not None and share >= _STORM_INDEX_MIN_INSURED_SHARE) else None); prod_exp = prod_usd
        groups.append({"group": g, "phenology_weight": round(phi, 3), "expected_loss_fraction_insurance_scale": round(float(S), 4), "S_production_scale": round(float(S / kappa), 4), "claim_probability": round(float(Pc), 3),
                       "liability_usd": L, "standing_value_usd": v, "insured_share": (round(share, 3) if share is not None else None), "expected_insurance_equivalent_usd": ins_usd, "loss_cost_of_S": round(lc, 4), "expected_production_loss_usd": prod_exp,
                       "confidence": {"citrus": "RMA-fitted; StormEvents detection 0.98; NASS county signal weak/unstable", "vegetable": "RMA-fitted (insured growers; low insured share)"}.get(g, "RMA-fitted; few freeze claims in this group")})
        tot_ins += ins_usd or 0.0; tot_prod += prod_usd or 0.0; tot_prod_exp += prod_exp or 0.0
    tmin_txt = f"{tmin_peak:.1f} °C" if np.isfinite(tmin_peak) else "not defined this time of year"
    name = D["names"].get(cc, cc)
    if tier[0] == "baseline":
        summary = f"{name} County on {day}: freeze hazard Fz = {F_win:.2f} °C-equivalent (farmland cold exceedance adjusted for clear-sky cooling; coldest farmland cell {tmin_txt}). No different from a winter month without a freeze; no insured crop loss is expected."
    else:
        top = sorted([g for g in groups if g["expected_loss_fraction_insurance_scale"] > 0], key=lambda g: -g["expected_loss_fraction_insurance_scale"])[:3]
        parts = "; ".join(f"{g['group']}: expected loss {100*g['expected_loss_fraction_insurance_scale']:.1f}% of expected season value, probability of an insurable loss {100*g['claim_probability']:.1f}%" for g in top)
        summary = (f"{name} County on {day}: freeze hazard Fz = {F_win:.2f} °C-equivalent (cold exceedance {F_raw:.1f} °C below local design temperature, clear-sky factor ×{np.sqrt(tcc_mult):.2f}; coldest farmland cell {tmin_txt} on {peak_day}" + (f", {100*frac_pk:.0f}% of farmland below its design temperature" if frac_pk is not None else "") + f") — {tier[0]}; {tier[1]}. Treating this as a freeze event. {parts}. "
                   f"Dollars are secondary (order of magnitude): expected insurance-equivalent payout ≈ ${tot_ins/1e6:.1f}M.")
    return {"county": name, "county_code": cc, "date": day, "hazard_type": "freeze", "primary_output": "expected loss fraction of expected season value by crop group; dollars secondary",
            "hazard": {"index": "Fz_C: farmland cold exceedance (PRISM) adjusted for clear-sky radiative cooling (ERA5 cloud), degC-equivalent; crop-layer dose = Fz_C^2", "F_day": round(float(recs[-1]["F"][ci] * np.sqrt(recs[-1]["mult"][ci])), 2), "F_window_max": round(F_win, 2), "cold_exceedance_raw_C": round(F_raw, 2), "window_days": (0 if int(window_days) == 0 else n_win), "peak_day": peak_day, "tmin_coldest_cell_C": (round(tmin_peak, 1) if np.isfinite(tmin_peak) else None), "tmin_coldest_cell_C_day": (round(tmin_day, 1) if np.isfinite(tmin_day) else None), "hours_le_0C": hours0, "ag_share_below_design_temp": frac_pk, "temperature_source": "PRISM 4 km daily tmin (ag-weighted exceedance); cloud ERA5", "cloud_cover_peak_night": (round(tcc_pk, 2) if tcc_pk == tcc_pk else None), "clear_sky_multiplier": round(tcc_mult, 3), "T_design_C": round(Z["T_design"][cc], 1), "formula": Z["formula"]},
            "tier_on_date": {"level": tier_day[0], "basis": tier_day[1]},
            "tier": {"level": tier[0], "basis": tier[1], "thresholds": dict(_FZ_TIERS.THRESHOLDS), "index": "Fz_C"}, "crop_groups": groups,
            "totals": {"expected_insurance_equivalent_usd": tot_ins, "expected_production_loss_usd": tot_prod_exp, "kappa": kappa}, "summary": summary,
            "limitations": ["freeze only (radiative/advective cold nights); hurricane, excess moisture and drought are separate axes", "temperature: PRISM 4 km daily minimum (observation-based) through 2026-03-31, cloud: ERA5; no live/forecast temperature path yet", "crop parameters from insured growers (RMA freeze-cause claims 2004-2024); citrus NASS county signal is weak", "county F uses the coldest ERA5 cell (28 km); orchard-scale cold pockets and frost protection are not represented"]}


def load_freeze_index_day(day: str) -> Dict[str, Any]:
    """Map payload (same contract as load_storm_index_day) for the freeze index on one day."""
    import re
    import numpy as np
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("invalid date; use YYYY-MM-DD")
    Z = _freeze_data(); D = Z["base"]
    from Agents import County_Daily_Freeze as CDF
    recs = CDF.window_values(day)   # the 30 days that end on this date; raises NotCached when a night has not been computed yet
    S_win = np.stack([r["S"] for r in recs]); year = min(int(day[:4]), 2024); kappa = _STORM_INDEX_KAPPA["value"]; groups_out = []
    for ci, cc in enumerate(Z["counties"]):
        win = S_win[:, ci, :].astype(float); s = win.max(axis=0); tp = int(win.max(axis=1).argmax()); rp = recs[tp]
        F = float(rp["F"][ci]); by_group = {g: round(float(s[gi]), 4) for gi, g in enumerate(Z["groups"])}
        vals = {g: float(D["vg"].loc[cc, g]) for g in Z["groups"] if cc in D["vg"].index and g in D["vg"].columns and D["vg"].loc[cc, g] == D["vg"].loc[cc, g] and float(D["vg"].loc[cc, g]) > 0}
        S_c = float(sum(s[Z["groups"].index(g)] * v for g, v in vals.items()) / sum(vals.values())) if vals else float(s.max())
        groups_out.append({"county": D["names"].get(cc, cc), "county_code": cc, "estimated_loss_usd": {"lower": 0.0, "central": 0.0, "upper": 0.0},
                           "storm_index": {"S_insurance_scale": round(S_c, 4), "S_production_scale": round(S_c / kappa, 4), "by_group_insurance_scale": by_group, "by_group_all_insurance_scale": by_group, "groups_grown": _grown_groups(cc, D["names"].get(cc, cc), year, D, Z["groups"]), "weighting": "standing value" if vals else "max", "dominant_group": Z["groups"][int(np.argmax(s))] if s.max() > 0 else None,
                                           "wind_ms": None, "rain_z": None, "freeze_F_C": round(F, 2), "freeze_Fz_C": round(float(F * np.sqrt(rp["mult"][ci])), 2), "tmin_C": (round(float(rp["tmin"][ci]), 1) if np.isfinite(rp["tmin"][ci]) else None), "T_design_C": (round(Z["T_design"][cc], 1) if Z["T_design"][cc] == Z["T_design"][cc] else None), "peak_day": rp["date"], "well_water_table_z": None, "well_sites": None}})
    return {"schema_version": "saved-geospatial-loss-map/v2", "run": f"freeze_index:{day}", "event": f"Freeze loss index, {day}", "event_date": day, "status": "research_daily_index", "warning": "Freeze index: S_g = 1-exp(-theta_g phi_g^gamma F), F = degC below the county design temperature (ERA5 coldest cell). Not observed loss.",
            "record_count": 0, "valued_record_count": 0, "estimated_loss_usd": {"central": 0.0}, "reporting_records": [], "aggregation": {"schema_version": "storm-index/v2", "group_by": "county", "unit": "county x 30-day window", "groups": groups_out}, "parcel_detail_mode": "none",
            "limitations": ["2004 to March 2026 from the research table, other nights computed once and cached", "freeze only"], "loss_month": day, "index_mode": True, "color_metric": "S_insurance_scale", "kappa": _STORM_INDEX_KAPPA, "hazard_type": "freeze", "date_range": [recs[0]["date"], recs[-1]["date"]], "window_days": len(recs), "peak_rule": "largest daily S in the window"}


# --- Drought/heat axis (loss_model_master_2026-10-04/AP_drought_heat). Append-only; remove this block to unplug. ---
_DROUGHT_CACHE: Dict[str, Any] = {}
_D_TIERS = [(2.78, "severe", "season-to-date Dz in the top 10% of insured field-crop county-seasons: 74% had a drought/heat claim above $100k (mean loss cost 0.9%); 64% were USDM severe-drought seasons"),
            (1.77, "likely", "top 25%: 67% had a claim above $100k (loss cost 0.8%); 21% USDM severe-drought seasons"), (1.34, "elevated", "above median: 48% had a claim above $100k (loss cost 0.5%); 13% USDM"),
            (-1.0, "baseline", "below the median insured field-crop season: 24% had a claim above $100k (loss cost 0.2%); USDM severe drought rare")]
# Season-level gate (policy: drought is cumulative; month-level tiers were too flat). Dz_season = (season-to-date mean SPEI-120 deficit + 0.75 x season-to-date max SPEI-30 deficit Jun-Sep) x exp(0.116 z heat), crop-free; tiers = quantiles of insured field-crop county-seasons 2004-2024.


def _drought_data() -> Dict[str, Any]:
    if _DROUGHT_CACHE:
        return _DROUGHT_CACHE
    import numpy as np
    D = _storm_assessment_data()
    z = np.load(_STORM_INDEX_DIR / "AP_drought_heat" / "daily_drought_2004_2026.npz", allow_pickle=True)
    fit = json.loads((_STORM_INDEX_DIR / "AP_drought_heat" / "fit_D_season_spei120.json").read_text(encoding="utf-8"))
    _DROUGHT_CACHE.update({"dates": [str(d) for d in z["dates"]], "didx": {str(d): i for i, d in enumerate(z["dates"])}, "counties": [str(c) for c in z["counties"]], "groups": [str(g) for g in z["groups"]], "D": z["D"], "nonirr": (z["nonirr_share"] if "nonirr_share" in z.files else None), "Dz": (z["Dz"] if "Dz" in z.files else z["D"]), "Dz_season": (z["Dz_season"] if "Dz_season" in z.files else z["D"]), "slow_season": (z["slow_season"] if "slow_season" in z.files else z["D"]), "S": z["S"], "params": fit["params"], "claim": fit["claim_layer"], "formula": str(z["formula"]), "base": D})
    return _DROUGHT_CACHE


def _drought_view(day: str, compute: bool):
    """Daily county drought values of one date as arrays over counties (and groups), from Agents/County_Daily_Drought.py: the research table where it covers the date,
    other dates computed once from gridMET and cached. Dz_season is the index of the date, over its own half-year (April to September, or October to March). S is
    the loss of the crop year to the date: the April to September value, final from October to December (Dz_final is the index that season ended at), zero from January to March."""
    from Agents import County_Daily_Drought as CDD
    Z = _drought_data()
    se = CDD.season_of(day); hy = CDD.half_year_of(day)
    rec = CDD.get_day(day, compute=compute)
    if rec is None:
        raise CDD.NotCached(day, [day])
    out = {"Dz_season": rec["Dz_season"], "Dz": rec["D"], "D": rec["D"], "slow": rec["slow"], "S": rec["S"], "first": Z["dates"][0], "last": (Z["dates"][-1] if day in Z["didx"] else day), "season": se, "half_year": hy}
    if se["ended"]:
        ref = CDD.get_day(se["reference_day"], compute=compute)
        if ref is None:
            raise CDD.NotCached(se["reference_day"], [se["reference_day"]])
        out["Dz_final"] = ref["Dz_season"]
    return out


_D_HALF_YEAR_NOTES = {"severe": "in the range of the top 10% of insured field-crop growing seasons", "likely": "in the range of the top 25% of insured field-crop growing seasons",
                      "elevated": "above the median insured field-crop growing season", "baseline": "below the median insured field-crop growing season"}


def assess_drought_risk(county: str, day: str, window_days: int = 0) -> Dict[str, Any]:
    """Drought/heat counterpart of assess_storm_risk. D = SPEI-120 deficit (gridMET P-PET, county farmland-weighted) on the day; S_g = season-to-date phenology-weighted response (Apr-Sep growing season).
    The index and its tier are those of the date, over its own half-year: April to September, or October to March (same formula, parameters and tier boundaries,
    user decision 2026-12-10). The loss is that of the crop year to the date: the season to the date from April to September, the final value of the season from
    October to December (season.status = "final"), and zero from January to March, before the season of the new year (season.status = "not started").
    Outside April to September the result carries tier_on_date (the date) beside tier (the season the loss follows), as the hurricane result does. Precomputed 2004-01-01..2026-10-09."""
    import re
    import numpy as np
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("invalid date; use YYYY-MM-DD")
    Z = _drought_data(); D = Z["base"]
    cc = county.zfill(3) if county.isdigit() else D["name_to_code"].get(county.lower().replace(" county", "").replace(" ", "").replace(".", ""))
    if cc is None or cc not in Z["counties"]:
        raise ValueError(f"unknown county: {county}")
    view = _drought_view(day, True)   # research table to 2026-10-09, other dates computed once from gridMET and cached
    ci = Z["counties"].index(cc); Dnow = float(view["Dz_season"][ci]); Dday = float(view["Dz"][ci]); D120 = float(view["D"][ci]); slow = float(view["slow"][ci])
    se = view["season"]; hy = view["half_year"]; ym = day[:7]; tier_of = lambda x: next((name, note) for thr, name, note in _D_TIERS if x >= thr)
    status = "final" if se["ended"] else "in season" if se["started"] else "not started"
    Dv = Dnow if status == "in season" else float(view["Dz_final"][ci]) if status == "final" else 0.0      # the index the loss follows: that of the April to September season
    tier = tier_of(Dv); tier_day = tier_of(Dnow)
    if status == "not started":
        tier = ("baseline", f"the April to September season of {se['year']} has not started")
    year = min(int(se["year"]), 2024); kappa = _STORM_INDEX_KAPPA["value"]; P = Z["params"]
    present = [g for g in Z["groups"] if ((cc, year, g) in D["liab"].index) or (cc in D["vg"].index and g in D["vg"].columns and D["vg"].loc[cc, g] == D["vg"].loc[cc, g] and float(D["vg"].loc[cc, g]) > 0)]
    groups = []; tot_ins = tot_prod = tot_prod_exp = 0.0
    for g in present:
        gi = Z["groups"].index(g); S = float(view["S"][ci, gi]); th = P["theta"][g]; eta = -np.log(max(1 - S, 1e-9)); k = Z["claim"]["kappa_claim"][g]; b = Z["claim"]["baseline_claim_prob"][g]; Pc = 1 - (1 - b) * np.exp(-k * eta)
        L, wts = _liab_shares(D, cc, g, ym); v = D["vg"].loc[cc, g] if (cc in D["vg"].index and g in D["vg"].columns) else None; v = float(v) if v is not None and v == v else None
        share = (L / v) if v else None; lc = _lc_of_d(S, wts, D["cov_levels"]) if wts is not None else S * 0.6
        ins_usd = float(lc * L) if L > 0 else None; prod_usd = (float(S / kappa * v) if (v and share is not None and share >= _STORM_INDEX_MIN_INSURED_SHARE) else None); prod_exp = prod_usd
        conf = {"peanut": "RMA-fitted; LOYO Spearman 0.34; field crops are the validated scope", "cotton": "RMA-fitted; LOYO 0.30", "grain_oilseed": "RMA-fitted; LOYO 0.25", "citrus": "theta≈0: insured citrus is irrigated and rarely claims drought; treat as not modelled", "vegetable": "theta≈0 (irrigated winter crops); not modelled", "sugarcane": "not modelled (irrigated, no claims)"}.get(g, "RMA-fitted; few drought claims in this group")
        groups.append({"group": g, "expected_loss_fraction_insurance_scale": round(S, 4), "S_production_scale": round(S / kappa, 4), "claim_probability": round(float(Pc), 3), "liability_usd": L, "standing_value_usd": v, "insured_share": (round(share, 3) if share is not None else None),
                       "non_irrigated_share_of_insured_liability": None, "expected_insurance_equivalent_usd": ins_usd, "loss_cost_of_S": round(lc, 4), "expected_production_loss_usd": prod_exp, "confidence": conf})
        tot_ins += ins_usd or 0.0; tot_prod += prod_usd or 0.0; tot_prod_exp += prod_exp or 0.0
    name = D["names"].get(cc, cc)
    top = sorted([g for g in groups if g["expected_loss_fraction_insurance_scale"] > 0.005], key=lambda g: -g["expected_loss_fraction_insurance_scale"])[:3]
    thresholds = {"elevated": 1.34, "likely": 1.77, "severe": 2.78}; index_text = f"Dz_season: season-to-date (Apr-Sep) mean SPEI-120 deficit + {P['flash_share_c']:g} x season max SPEI-30 deficit, x exp({P['heat_coef']:g} z heat); gridMET 4 km farmland-weighted, crop-free"
    limitations = ["drought/heat axis only; S is a season-to-date accumulation (Apr-Sep), not a single-day impact", "crop parameters from RMA drought/heat claims: valid for field crops; irrigated groups (citrus, vegetables, sugarcane) have theta≈0", "kappa borrowed from the hurricane line", "gridMET through 2026-10-09; no forecast path", "heat enters as a multiplier (z of 30-day degree-days > 32 C), permutation p = 0; a non-irrigated-share modifier (RMA practice codes) was tested and rejected (coefficient of the wrong sign at the global optimum)"]
    if status != "in season":      # October to March: the index of the date over its own half-year, and the loss of the crop year
        start = hy["start"].isoformat(); day_note = f"Dz of the October to March half-year to the date, {_D_HALF_YEAR_NOTES[tier_day[0]]}"
        head = (f"{name} County on {day}: dry-heat hazard Dz = {Dnow:.3f} for the October to March half-year to date ({tier_day[0]}; mean 120-day deficit since {start} {slow:.2f} sigma; "
                f"today's 120-day SPEI deficit {D120:.2f}). ")
        if status == "final":
            parts = "; ".join(f"{g['group']}: final expected loss {100*g['expected_loss_fraction_insurance_scale']:.1f}% of expected season value, probability of an insurable loss {100*g['claim_probability']:.1f}%" for g in top) or "no field-crop group above 0.5%"
            summary = (head + f"The expected loss is that of the April to September season of {se['year']}, which ended on {se['year']}-09-30 at Dz = {Dv:.3f} ({tier[0]}). {parts}. "
                       f"Dollars are secondary: expected insurance-equivalent payout ≈ ${tot_ins/1e6:.1f}M.")
        else:
            summary = head + f"The April to September season of {se['year']} has not started, so the expected dry-heat loss of the crop year is 0.0% for every crop group so far."
        season = {"year": int(se["year"]), "ended": bool(se["ended"]), "status": status, "season_end": f"{se['year']}-09-30", "values_as_of": (se["reference_day"] if status == "final" else day)}
        return {"county": name, "county_code": cc, "date": day, "hazard_type": "drought", "season": season,
                "half_year": {"label": hy["label"], "start": start, "end": hy["end"].isoformat()},
                "primary_output": "dry-heat index and tier of the date; expected loss fraction of the crop year to the date by crop group; dollars secondary",
                "hazard": {"index": index_text + "; from October to March the same over the half-year since 1 October, with the December to March maximum of the 30-day deficit and the heat term at its floor", "Dz_season_to_date": round(Dv, 3), "Dz_half_year_to_date": round(Dnow, 3),
                           "seasonal_mean_spei120_deficit": round(slow, 3), "Dz_day": round(Dday, 3), "spei120_deficit_day": round(D120, 3), "formula": Z["formula"]},
                "tier": {"level": tier[0], "basis": tier[1], "thresholds": thresholds, "index": "Dz_season (quantiles of insured field-crop county-seasons)"},
                "tier_on_date": {"level": tier_day[0], "basis": day_note},
                "loss_season": {"year": int(se["year"]), "status": status, "season_end": f"{se['year']}-09-30", "Dz": round(Dv, 3), "tier": tier[0]},
                "crop_groups": groups, "totals": {"expected_insurance_equivalent_usd": tot_ins, "expected_production_loss_usd": tot_prod_exp, "kappa": kappa}, "summary": summary,
                "limitations": limitations + ["from October to March the index is that of the date's own half-year, and the loss is that of the April to September season: final from October to December, zero before April"]}
    if tier[0] == "baseline":
        summary = f"{name} County on {day}: season-to-date drought hazard Dz = {Dv:.3f} (seasonal deficit {slow:.2f} sigma plus flash deficit, heat-adjusted; today's 120-day SPEI deficit {D120:.2f}). " + "Below the median insured field-crop season so far: small drought/heat claims are common in field crops every year (about 1 in 4 below-median seasons still has a claim above $100k), but no unusual season-level loss is indicated by the weather."
    else:
        parts = "; ".join(f"{g['group']}: season-to-date expected loss {100*g['expected_loss_fraction_insurance_scale']:.1f}% of expected season value, probability of an insurable loss {100*g['claim_probability']:.1f}%" for g in top) or "no field-crop group above 0.5%"
        summary = (f"{name} County on {day}: season-to-date drought hazard Dz = {Dv:.3f} ({tier[0]}; {tier[1]}). Seasonal 120-day deficit so far {slow:.2f} sigma; today's 120-day SPEI deficit {D120:.2f}. Treating this as a drought season. {parts}. Field crops (peanut, cotton, corn/soy) are the validated scope; citrus, vegetables and sugarcane are irrigated and not modelled. "
                   f"Dollars are secondary: expected insurance-equivalent payout ≈ ${tot_ins/1e6:.1f}M.")
    season = {"year": int(se["year"]), "ended": False, "status": "in season", "season_end": f"{se['year']}-09-30", "values_as_of": day}
    return {"county": name, "county_code": cc, "date": day, "hazard_type": "drought", "season": season, "primary_output": "season-to-date expected loss fraction of expected season value by crop group; dollars secondary",
            "hazard": {"index": index_text, "Dz_season_to_date": round(Dv, 3), "seasonal_mean_spei120_deficit": round(slow, 3), "Dz_day": round(Dday, 3), "spei120_deficit_day": round(D120, 3), "formula": Z["formula"]},
            "tier": {"level": tier[0], "basis": tier[1], "thresholds": thresholds, "index": "Dz_season (quantiles of insured field-crop county-seasons)"}, "crop_groups": groups,
            "totals": {"expected_insurance_equivalent_usd": tot_ins, "expected_production_loss_usd": tot_prod_exp, "kappa": kappa}, "summary": summary,
            "limitations": limitations}


def load_drought_index_day(day: str) -> Dict[str, Any]:
    import re
    import numpy as np
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("invalid date; use YYYY-MM-DD")
    Z = _drought_data(); D = Z["base"]
    view = _drought_view(day, False)   # raises NotCached for a date that has to be computed first. The loss is that of the crop year to the date (final from October, zero before April)
    se = view["season"]; kappa = _STORM_INDEX_KAPPA["value"]; groups_out = []; year = min(int(se["year"]), 2024)
    for ci, cc in enumerate(Z["counties"]):
        s = view["S"][ci, :].astype(float); Dv = float(view["Dz_season"][ci]); by_group = {g: round(float(s[gi]), 4) for gi, g in enumerate(Z["groups"])}
        vals = {g: float(D["vg"].loc[cc, g]) for g in Z["groups"] if cc in D["vg"].index and g in D["vg"].columns and D["vg"].loc[cc, g] == D["vg"].loc[cc, g] and float(D["vg"].loc[cc, g]) > 0}
        S_c = float(sum(s[Z["groups"].index(g)] * v for g, v in vals.items()) / sum(vals.values())) if vals else float(s.max())
        groups_out.append({"county": D["names"].get(cc, cc), "county_code": cc, "estimated_loss_usd": {"lower": 0.0, "central": 0.0, "upper": 0.0},
                           "storm_index": {"S_insurance_scale": round(S_c, 4), "S_production_scale": round(S_c / kappa, 4), "by_group_insurance_scale": by_group, "by_group_all_insurance_scale": by_group, "groups_grown": _grown_groups(cc, D["names"].get(cc, cc), year, D, Z["groups"]), "weighting": "standing value" if vals else "max", "dominant_group": Z["groups"][int(np.argmax(s))] if s.max() > 0 else None, "wind_ms": None, "rain_z": None, "drought_D_sigma": round(Dv, 2)}})
    return {"schema_version": "saved-geospatial-loss-map/v2", "run": f"drought_index:{day}", "event": f"Drought loss index, {day}", "event_date": day, "season": se, "status": "research_daily_index", "warning": "Drought index: D = SPEI-120 deficit (gridMET); S_g = season-to-date phenology-weighted response fitted on RMA drought/heat claims (field crops). Not observed loss.",
            "record_count": 0, "valued_record_count": 0, "estimated_loss_usd": {"central": 0.0}, "reporting_records": [], "aggregation": {"schema_version": "storm-index/v2", "group_by": "county", "unit": "county x day", "groups": groups_out}, "parcel_detail_mode": "none",
            "limitations": ["2004 to 2026-10-09 from the research table, other dates computed once from gridMET and NBM and cached", "drought/heat only; field crops"], "loss_month": day, "index_mode": True, "color_metric": "S_insurance_scale", "kappa": _STORM_INDEX_KAPPA, "hazard_type": "drought", "date_range": [view["first"], view["last"]]}


# --- Dollar policy (2026-10-11): percentages are the product; dollars only on explicit request, with a fixed accuracy caveat. Append-only. ---
_DOLLAR_CAVEAT = ("Dollar estimates are not accurate: on large county-months (recorded payout above $100k) they are within one order of magnitude (a factor of 10) of the observed payout in about 92% of cases, "
                  "within a factor of five in 78% and within a factor of two in 40%, and the daily estimate typically runs below large payouts (median predicted/recorded 0.79). Use them only as a rough order of magnitude.")   # AN_assessment/dollar_accuracy_v4.json, 2026-12-09 (per-day wind table)
_DOLLAR_KEYS_GROUP = ("liability_usd", "standing_value_usd", "expected_insurance_equivalent_usd", "loss_cost_of_S", "expected_production_loss_usd")


def _finite_json(value):
    """Non-finite floats become None so the result is strict JSON (HTTP responses, traces, receipts)."""
    import math
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _finite_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_finite_json(v) for v in value]
    return value


def apply_dollar_policy(result: Dict[str, Any], include_dollars: bool = False) -> Dict[str, Any]:
    return _finite_json(_apply_dollar_policy(result, include_dollars))


def _apply_dollar_policy(result: Dict[str, Any], include_dollars: bool = False) -> Dict[str, Any]:
    """Default: percentages only. include_dollars=True returns the dollar fields plus the accuracy caveat."""
    import re
    summary = result.get("summary", "")
    summary = re.sub(r"\s*Dollar(s| figures) (are|is) secondary[^.]*?:\s*(.*?)\.(\s|$)", " ", summary, flags=re.S)
    summary = re.sub(r"\s*Retrospective check for \S+: model \$[\d.]+M, observed RMA \$[\d.]+M\.", "", summary)
    if include_dollars:
        tot = result.get("totals", {}); retro = result.get("retrospective")
        extra = (f" Rough dollar estimate (low accuracy): expected insurance-equivalent payout ≈ ${tot.get('expected_insurance_equivalent_usd', 0)/1e6:.1f}M."
                 + (f" Retrospective model ${(retro.get('u1_expected_indemnity_usd') or 0)/1e6:.1f}M vs observed RMA ${(retro.get('observed_weather_cause_indemnity_usd') or 0)/1e6:.1f}M for {retro.get('month')}." if retro else "") + " " + _DOLLAR_CAVEAT)
        result["summary"] = summary.strip() + extra; result["dollar_caveat"] = _DOLLAR_CAVEAT; return result
    result["summary"] = (summary.strip() + " Dollar estimates are available on request but are low-accuracy (order of magnitude only).").strip()
    for g in result.get("crop_groups", []):
        for k in _DOLLAR_KEYS_GROUP: g.pop(k, None)
    result.pop("retrospective", None)
    t = result.get("totals", {})
    for k in ("expected_insurance_equivalent_usd", "expected_production_loss_usd"): t.pop(k, None)
    result["dollars"] = "withheld by policy; ask for dollar estimates explicitly (include_dollars=true)"
    return result
