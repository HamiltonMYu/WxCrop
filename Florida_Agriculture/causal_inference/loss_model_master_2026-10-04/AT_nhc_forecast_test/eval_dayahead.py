#!/usr/bin/env python3
"""v3 evaluation (policy_v3_dayahead.json): hurricane forecast with lead counted to the target day. Reuses the harness of eval_daily_v2.py unchanged (everything above its 'out = {"meta"' line).
Inputs: daily_wind_dayahead.csv (build_dayahead.py), daily_wind.csv, advisory_index.csv. Output eval_dayahead.json."""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
exec(open(HERE / "eval_daily_v2.py").read().split('out = {"meta"')[0])
import build_ofcl_wind as B
DA = pd.read_csv(HERE / "daily_wind_dayahead.csv", dtype={"county_code": str}); DA["county_code"] = DA.county_code.str.zfill(3); DA["day"] = pd.to_datetime(DA.day)
ONSET = {s: pd.Timestamp(t) for s, t in A[A.source == "analysis"].set_index("storm_id").onset.items()}
ADV = {s: [d for d in sorted(a) if 0 in a[d] and len(a[d]) >= 2] for s, a in ((s, B.parse_adeck(s)) for s in STORMS)}
HH = {"primary": 12, "early": 0}; out = {"meta": {"policy": "policy_v3_dayahead.json", "rain": "observed for every source", "n_storms": len(STORMS)}, "sources": {}, "era5_on_same_storms": {}, "per_storm": {}}

def per_storm(arr, storms, days_of):
    rows = []
    for sid in storms:
        idx = window(sid, days_of(sid))
        if len(idx) == 0: continue
        w, H, S = storm_values(arr, sid, idx); w0, H0, S0 = storm_values("hurdat_daily", sid, idx); Lb = LIAB[sid]
        ref, src = float(np.nansum(S0 * Lb) / 1e6), float(np.nansum(S * Lb) / 1e6)
        rows.append({"storm_id": sid, "name": f"{NAME.get(sid, sid)} {sid[-4:]}", "ref_loss_musd": round(ref, 2), "src_loss_musd": round(src, 2), "ratio": round(src / ref, 3) if ref > 0 else None,
                     "Hmax_ref": round(float(H0.max()), 2), "Hmax_src": round(float(H.max()), 2), "n_ge1_ref": int((H0 >= 1).sum()), "n_ge1_src": int((H >= 1).sum()), "wmax_ref": round(float(w0.max()), 1), "wmax_src": round(float(w.max()), 1)})
    return rows

for var, hh in HH.items():
    for Ld in (1, 2, 3, 4):
        df = DA[(DA.variant == var) & (DA.lead_days == Ld)]; w = V.w_daily(C, df); arr = (w, V.H_daily(C, w), V.S_daily(C, w)); days = {s: sorted(set(g.day)) for s, g in df.groupby("storm_id")}
        storms = [s for s in STORMS if any(d <= ONSET[s].normalize() - pd.Timedelta(days=Ld) + pd.Timedelta(hours=hh) for d in ADV[s])]; do = (lambda s, days=days: days.get(s, []))
        key = f"{var}_day_{Ld}"; r = evaluate(collect(arr, storms, do)); r["storms_without_forecast_field"] = [s for s in storms if s not in days]; out["sources"][key] = r
        out["era5_on_same_storms"][key] = evaluate(collect("era5_only", storms, do)); out["per_storm"][key] = per_storm(arr, storms, do)
        print(key, r["n_storms"], "rank", r["ranking"]["per_storm_spearman_H_tiered"]["median"], "freq1", r["tiers"]["county_storm"]["H>=1"]["freq_ratio"], "sev", r["tiers"]["storm_level"]["H>=4"]["hits"], "/", r["tiers"]["storm_level"]["H>=4"]["ref_yes"], "fa", r["tiers"]["storm_level"]["H>=4"]["false_alarms"],
              "loss", r["loss"]["loss_ratio"], r["ci95_storm_bootstrap"]["loss_ratio"], "era5 loss", out["era5_on_same_storms"][key]["loss"]["loss_ratio"], flush=True)
# the v2 onset-lead sources per storm, for the same per-storm view
for Lh in (0, 24, 48, 72):
    do = (lambda s, Lh=Lh: DAYS_TRUE.get((f"lead_{Lh}", s), [])); out["per_storm"][f"v2_strict_lead_{Lh}"] = per_storm(f"strict_lead_{Lh}", sorted(TRUE[f"lead_{Lh}"]), do)
out["per_storm"]["era5_only"] = per_storm("era5_only", STORMS, lambda s: [])
# official forecast against the model forecast (NBM gust / 1.3) on the 2021-2024 storms, same target-day lead (addendum_nbm_wind)
NB_ = pd.read_csv(HERE / "daily_wind_nbm_dayahead.csv", dtype={"county_code": str}); NB_["county_code"] = NB_.county_code.str.zfill(3); NB_["day"] = pd.to_datetime(NB_.day); out["nbm_2021_2024"] = {}
for Ld in (1, 2, 3):
    df = DA[(DA.variant == "primary") & (DA.lead_days == Ld)]; w = V.w_daily(C, df); arr = (w, V.H_daily(C, w), V.S_daily(C, w)); days = {s: sorted(set(g.day)) for s, g in df.groupby("storm_id")}
    storms = [s for s in sorted(set(NB_.storm_id)) if any(d <= ONSET[s].normalize() - pd.Timedelta(days=Ld) + pd.Timedelta(hours=12) for d in ADV[s])]
    wn = V.w_daily(C, NB_[NB_.lead_days == Ld]); arrn = (wn, V.H_daily(C, wn), V.S_daily(C, wn))
    out["nbm_2021_2024"][f"day_{Ld}"] = {"storms": [f"{NAME.get(s, s)} {s[-4:]}" for s in storms], "ofcl": evaluate(collect(arr, storms, (lambda s, days=days: days.get(s, [])))), "nbm": evaluate(collect(arrn, storms, lambda s: [])), "era5": evaluate(collect("era5_only", storms, lambda s: []))}
    x = out["nbm_2021_2024"][f"day_{Ld}"]; print("NBM day", Ld, len(storms), "MAE15 ofcl/nbm/era5", x["ofcl"]["wind"]["MAE_either15"], x["nbm"]["wind"]["MAE_either15"], x["era5"]["wind"]["MAE_either15"], "loss", x["ofcl"]["loss"]["loss_ratio"], x["nbm"]["loss"]["loss_ratio"], x["era5"]["loss"]["loss_ratio"], flush=True)
json.dump(out, open(HERE / "eval_dayahead.json", "w"), indent=1, default=float); print("DONE", f"{time.time()-t0:.0f}s")
