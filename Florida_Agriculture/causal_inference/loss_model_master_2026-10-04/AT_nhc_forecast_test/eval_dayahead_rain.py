#!/usr/bin/env python3
"""Forecast rain with lead counted to the target day (policy_v3_dayahead.json, addendum_rain). Harness of eval_daily_v2.py unchanged.
Sources on the 2021-2024 storms: (b) day-lead official wind + observed rain, (c) + NBM rain, (d) best-track wind + NBM rain; reference = best-track wind + observed rain.
Inputs: daily_wind_dayahead.csv, daily_rain_nbm_dayahead.csv. Output eval_dayahead_rain.json."""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
exec(open(HERE / "eval_daily_v2.py").read().split('out = {"meta"')[0])
import build_ofcl_wind as B
DA = pd.read_csv(HERE / "daily_wind_dayahead.csv", dtype={"county_code": str}); DA["county_code"] = DA.county_code.str.zfill(3); DA["day"] = pd.to_datetime(DA.day); DA = DA[DA.variant == "primary"]
R = pd.read_csv(HERE / "daily_rain_nbm_dayahead.csv", dtype={"county_code": str}); R["county_code"] = R.county_code.str.zfill(3); R["day"] = pd.to_datetime(R.day)
NBM_STORMS = sorted(pd.read_csv(HERE / "daily_wind_nbm.csv", usecols=["storm_id"]).storm_id.unique())
ONSET = {s: pd.Timestamp(t) for s, t in A[A.source == "analysis"].set_index("storm_id").onset.items()}
ADV = {s: [d for d in sorted(a) if 0 in a[d] and len(a[d]) >= 2] for s, a in ((s, B.parse_adeck(s)) for s in NBM_STORMS)}
mu, sd = C["P"]["r_standardization"]["mean_log1p_rmax"], C["P"]["r_standardization"]["sd_log1p_rmax"]
z = np.load(V.IP / "daily_factors.npz", allow_pickle=True); zd = pd.to_datetime(z["dates"]); keep = (zd >= "2004-01-01") & (zd <= "2024-12-31"); OBS = z["values"][keep][..., 1]; HAS_OBS = np.isfinite(OBS).mean(0) > 0.5
def HS(w, r_t):
    H = (np.maximum(w - C["w0"], 0) / 15) ** C["rho"] * np.exp(C["a"] * r_t)
    return H, np.stack([1 - np.exp(-C["th"][i] * C["ph"][g].values[C["doy"] - 1][:, None].clip(0.02, 1) ** C["gamma"] * H) for i, g in enumerate(GROUPS)], axis=-1)
assert np.array_equal(HS(W["hurdat_daily"], C["r_t"])[0], HD["hurdat_daily"])
out = {"meta": {"policy": "policy_v3_dayahead.json addendum_rain", "monroe": "keeps the harness value (0 mm)"}, "leads": {}}
for Ld in (1, 2, 3):
    df = DA[DA.lead_days == Ld]; w = V.w_daily(C, df); days = {s: sorted(set(g.day)) for s, g in df.groupby("storm_id")}; do = (lambda s, days=days: days.get(s, []))
    storms = [s for s in NBM_STORMS if any(d <= ONSET[s].normalize() - pd.Timedelta(days=Ld) + pd.Timedelta(hours=12) for d in ADV[s])]
    rain = np.nan_to_num(OBS).copy(); replaced = np.zeros(len(dates), bool); clash = []
    for sid in storms:
        for t in window(sid, do(sid)):
            d = dates[t]; rr = R[(R.lead_days == Ld) & (R.storm_id == sid) & (R.day == d)]; assert len(rr) == len(cs), (Ld, sid, d, len(rr))
            if replaced[t]: clash.append([str(d.date()), sid]); continue
            v = rr.set_index("county_code").rain_mm.reindex(cs).values; rain[t] = np.where(HAS_OBS, np.where(np.isfinite(v), v, np.expm1(mu)), 0.0); replaced[t] = True
    r_fc = (np.log1p(rain) - mu) / sd; assert np.array_equal(r_fc[~replaced], C["r_t"][~replaced])
    arrs = {"b_nhc_wind_obs_rain": (w,) + HS(w, C["r_t"]), "c_nhc_wind_nbm_rain": (w,) + HS(w, r_fc), "d_besttrack_wind_nbm_rain": (W["hurdat_daily"],) + HS(W["hurdat_daily"], r_fc)}
    res = {"storms": [f"{NAME.get(s, s)} {s[-4:]}" for s in storms], "forecast_rain_days": int(replaced.sum()), "clash": clash, "sources": {}, "per_storm": []}
    Xs = {k: collect(a, storms, do) for k, a in arrs.items()}
    for k, X in Xs.items(): res["sources"][k] = evaluate(X)
    tt = np.nonzero(replaced)[0]; f = rain[tt][:, HAS_OBS].ravel(); o = np.nan_to_num(OBS)[tt][:, HAS_OBS].ravel()
    res["rain"] = {"n": int(len(o)), "mean_obs_mm": round(float(o.mean()), 2), "mean_nbm_mm": round(float(f.mean()), 2), "ratio_of_means": round(float(f.mean() / o.mean()), 3), "obs_ge_50mm": {"n": int((o >= 50).sum()), "mean_obs_mm": round(float(o[o >= 50].mean()), 1), "mean_nbm_mm": round(float(f[o >= 50].mean()), 1)}}
    for i, sid in enumerate(storms):
        row = {"storm": f"{NAME.get(sid, sid)} {sid[-4:]}", "loss_ref_musd": round(float(np.nansum(Xs["b_nhc_wind_obs_rain"]["S0"][i] * LIAB[sid]) / 1e6), 2), "maxH_ref": round(float(Xs["b_nhc_wind_obs_rain"]["H0"][i].max()), 2)}
        for k, X in Xs.items(): row[f"loss_{k[0]}_musd"] = round(float(np.nansum(X["S"][i] * LIAB[sid]) / 1e6), 2); row[f"maxH_{k[0]}"] = round(float(X["H"][i].max()), 2); row[f"n_H>=1_{k[0]}"] = int((X["H"][i] >= 1).sum())
        row["n_H>=1_ref"] = int((Xs["b_nhc_wind_obs_rain"]["H0"][i] >= 1).sum()); res["per_storm"].append(row)
    out["leads"][f"day_{Ld}"] = res
    print(f"day {Ld}: {len(storms)} storms, fc days {int(replaced.sum())};", " | ".join(f"{k[0]}: rank {v['ranking']['per_storm_spearman_H_tiered']['median']} freq1 {v['tiers']['county_storm']['H>=1']['freq_ratio']} sev {v['tiers']['storm_level']['H>=4']['hits']}/{v['tiers']['storm_level']['H>=4']['ref_yes']}+{v['tiers']['storm_level']['H>=4']['false_alarms']}FA loss {v['loss']['loss_ratio']} {v['ci95_storm_bootstrap']['loss_ratio']}" for k, v in res["sources"].items()), flush=True)
json.dump(out, open(HERE / "eval_dayahead_rain.json", "w"), indent=1, default=float); print("DONE", f"{time.time()-t0:.0f}s")
