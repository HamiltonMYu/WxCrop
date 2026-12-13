#!/usr/bin/env python3
"""Dollar conversion for freezes and dry heat against recorded payouts (policy.json). Product interface, deployed parameters. Output dollar_test.json and two unit tables (csv, not committed)."""
import sys, json, calendar
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr
_ROOT = Path(__file__).resolve().parents[4]; sys.path.insert(0, str(_ROOT)); sys.path.insert(0, str(_ROOT / "Agents"))
import Agents.Geospatial_Loss_Reporting_Agent as G
HERE = Path(__file__).resolve().parent; M = HERE.parent
Zf = G._freeze_data(); Zd = G._drought_data(); D = Zf["base"]; counties = Zf["counties"]; assert counties == Zd["counties"] and len(counties) == 67

def stats(pred, obs, sel):
    p, o = pred[sel], obs[sel]; ok = (p > 0) & (o > 0); r = np.where(ok, p / np.where(o > 0, o, 1), np.nan); n = int(sel.sum())
    within = lambda k: round(float(((r >= 1 / k) & (r <= k)).sum() / n), 3) if n else None
    return {"n": n, "n_both_positive": int(ok.sum()), "within_2x": within(2), "within_5x": within(5), "within_10x": within(10), "median_ratio": (round(float(np.nanmedian(r)), 3) if ok.any() else None),
            "q25_ratio": (round(float(np.nanpercentile(r, 25)), 3) if ok.any() else None), "q75_ratio": (round(float(np.nanpercentile(r, 75)), 3) if ok.any() else None), "total_ratio": (round(float(p.sum() / o.sum()), 3) if o.sum() > 0 else None),
            "sum_pred_musd": round(float(p.sum() / 1e6), 2), "sum_obs_musd": round(float(o.sum() / 1e6), 2)}
def report(T, tiers):
    pred, obs, tier = T.pred.values, T.obs.values, T.tier.values; el = tier != "baseline"; out = {"n_units": len(T), "n_elevated_or_above": int(el.sum()), "n_obs_gt_100k": int((obs > 1e5).sum()), "n_pred_gt_100k": int((pred > 1e5).sum()),
        "all_units": stats(pred, obs, np.ones(len(T), bool)), "elevated_or_above": stats(pred, obs, el), "by_tier": {t: stats(pred, obs, tier == t) for t in tiers},
        "spearman_all": round(float(spearmanr(pred, obs)[0]), 3), "spearman_elevated_or_above": (round(float(spearmanr(pred[el], obs[el])[0]), 3) if el.sum() > 5 else None),
        "obs_gt_100k": stats(pred, obs, obs > 1e5), "obs_gt_100k_and_elevated": stats(pred, obs, (obs > 1e5) & el), "pred_gt_100k": stats(pred, obs, pred > 1e5),
        "share_of_recorded_dollars_in_elevated_or_above": round(float(obs[el].sum() / obs.sum()), 3) if obs.sum() > 0 else None, "share_of_obs_gt_100k_units_in_elevated_or_above": round(float(((obs > 1e5) & el).sum() / max((obs > 1e5).sum(), 1)), 3)}
    return out
res = {"policy": "policy.json"}
# ---- freeze: county x winter month
pf = pd.read_csv(M / "AO_freeze/panel_prism_winter.csv.gz", dtype={"county_code": str}); pf["county_code"] = pf.county_code.str.zfill(3); of = pf.groupby(["county_code", "loss_ym"]).I_freeze.sum().to_dict(); rows = []
for y in range(2004, 2025):
    for m in (1, 2, 3, 11, 12):
        nd = calendar.monthrange(y, m)[1]; ym = f"{y:04d}-{m:02d}"
        for cc in counties:
            a = G.assess_freeze_risk(cc, f"{ym}-{nd:02d}", nd)
            rows.append({"county_code": cc, "unit": ym, "index": a["hazard"]["F_window_max"], "tier": a["tier"]["level"], "pred": float(a["totals"]["expected_insurance_equivalent_usd"] or 0.0), "obs": float(of.get((cc, ym), 0.0)),
                         "liability": float(sum(g["liability_usd"] or 0 for g in a["crop_groups"]))})
Tf = pd.DataFrame(rows); Tf.to_csv(HERE / "freeze_county_month.csv", index=False); res["freeze"] = report(Tf, ["baseline", "elevated", "likely", "severe"]); res["freeze"]["recorded_total_in_panel_musd"] = round(float(pf.I_freeze.sum() / 1e6), 2); print("freeze done", len(Tf), flush=True)
# ---- dry heat: county x season
ps = pd.read_csv(M / "AP_drought_heat/panel_season_spei120.csv.gz", dtype={"county_code": str}); ps["county_code"] = ps.county_code.str.zfill(3); ps["year"] = ps.year.astype(int); od = ps.groupby(["county_code", "year"]).I.sum().to_dict()
LC = [c for c in ps.columns if c.startswith("L_cov_")]; lev = np.array([float(c.split("_")[-1]) for c in LC]); pan = {(r.county_code, r.year, r.group): r for r in ps.itertuples()}; rows = []
for y in range(2004, 2025):
    for cc in counties:
        a = G.assess_drought_risk(cc, f"{y}-09-30"); alt = 0.0
        for g in a["crop_groups"]:
            r = pan.get((cc, y, g["group"]))
            if r is not None and r.liability > 0: alt += G._lc_of_d(float(g["expected_loss_fraction_insurance_scale"]), np.array([getattr(r, c.replace(".", "_")) if hasattr(r, c.replace(".", "_")) else ps.loc[r.Index, c] for c in LC], float), lev) * float(r.liability)
        rows.append({"county_code": cc, "unit": y, "index": a["hazard"]["Dz_season_to_date"], "tier": a["tier"]["level"], "pred": float(a["totals"]["expected_insurance_equivalent_usd"] or 0.0), "pred_panel_liability": alt, "obs": float(od.get((cc, y), 0.0)),
                     "liability": float(sum(g["liability_usd"] or 0 for g in a["crop_groups"])), "liability_panel": float(ps[(ps.county_code == cc) & (ps.year == y)].liability.sum())})
Td = pd.DataFrame(rows); Td.to_csv(HERE / "dryheat_county_season.csv", index=False); res["dry_heat"] = report(Td, ["baseline", "elevated", "likely", "severe"]); res["dry_heat"]["recorded_total_in_panel_musd"] = round(float(ps.I.sum() / 1e6), 2)
res["dry_heat_panel_liability"] = report(Td.assign(pred=Td.pred_panel_liability), ["baseline", "elevated", "likely", "severe"]); res["dry_heat"]["liability_interface_over_panel"] = round(float(Td.liability.sum() / Td.liability_panel.sum()), 3); print("dry heat done", len(Td), flush=True)
# ---- hurricane with the same code (H >= 1 county-months only; that table holds no baseline units)
h = pd.read_csv(M / "AN_assessment/assessment_vs_rma_all_storm_county_months_v4.csv"); h = h.rename(columns={"exp_ins": "pred"}); h["pred"] = h.pred.fillna(0.0); h["obs"] = h.obs.fillna(0.0)
res["hurricane_H_ge_1"] = report(h, ["elevated", "likely", "severe"])
json.dump(res, open(HERE / "dollar_test.json", "w"), indent=1); print("DONE")
