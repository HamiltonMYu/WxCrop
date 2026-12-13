"""Does placing a storm's county wind on the day of closest approach and one day either side (the deployed daily table) matter for the conclusions that use the daily table?
Declared before running (2026-12-08). Parameters are the deployed ones and are not refitted: the loss model, the design test and the tier frequencies are fitted on the
county-month panel, which holds one wind value per storm and county-month and does not read the daily table. The daily table enters (a) the detection of cyclone county-days,
(b) the external county-order checks through window maxima, (c) the values served for one date. Wind rules compared:
  deployed     storm-total county p90 on the closest day and the day before and after, gust/1.3 elsewhere (AH_new_S/daily_S_storm_2004_2024.npz)
  perday       best-track field by UTC day, county p90 of that day, where it is above zero; gust/1.3 elsewhere
  perday_rows  the same field wherever the best-track file has a row, zeros included (the rule of the forecast test, AT_nhc_forecast_test/v2_common.w_daily)
  closest_only storm-total county p90 on the closest day alone, gust/1.3 elsewhere (separates the placement from the value)
Writes results.json. Reads only."""
import json, sys, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; sys.path.insert(0, str(M / "AT_nhc_forecast_test")); import v2_common as V
C = V.load("deployed"); L = V.load_labels(C); dates, cs, didx, cidx = C["dates"], C["cs"], C["didx"], C["cidx"]
zo = np.load(M / "AH_new_S/daily_S_storm_2004_2024.npz", allow_pickle=True); assert list(pd.to_datetime(zo["dates"])) == list(dates) and [str(c) for c in zo["counties"]] == cs
w_dep = zo["w_day"].astype(float); gust = C["w_era"] / 1.3
hd = C["D"][C["D"].source == "hurdat"]
w_rows = V.w_daily(C, hd); w_pd = V.w_daily(C, hd[hd.w_p90 > 0])
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["day"] = pd.to_datetime(S_st.closest_time).dt.normalize()
w_h1 = np.zeros_like(gust); w_h3 = np.zeros_like(gust)
for r in S_st.itertuples():
    if r.day in didx and r.county_code in cidx and r.w_h_p90 > 0:
        t, c = didx[r.day], cidx[r.county_code]; w_h1[t, c] = max(w_h1[t, c], r.w_h_p90)
        for off in (-1, 0, 1):
            if 0 <= t + off < len(dates): w_h3[t + off, c] = max(w_h3[t + off, c], r.w_h_p90)
w_close = np.where(w_h1 > 0, w_h1, gust); rebuilt = np.where(w_h3 > 0, w_h3, gust)
RULES = {"deployed": w_dep, "perday": w_pd, "perday_rows": w_rows, "closest_only": w_close}
yTC = L["yTC"].reshape(w_dep.shape).astype(bool); storm_any = (w_h3 > 0).any(axis=1); pm3 = storm_any.copy()
for off in range(-3, 4): pm3 |= np.roll(storm_any, off)
tier = lambda h: np.digitize(h, V.H_TIERS)                        # 0 baseline, 1 elevated, 2 likely, 3 severe
month = dates.strftime("%Y-%m"); Hm = lambda h: pd.DataFrame(h, index=month, columns=cs).groupby(level=0).max().values
def win30(h): return pd.DataFrame(h).rolling(30, min_periods=1).max().values
out = {"n_county_days": int(yTC.size), "cyclone_county_days": int(yTC.sum()), "storm_days_any_county": int(storm_any.sum()),
       "deployed_table_reproduced_max_abs_diff_ms": float(np.abs(rebuilt - w_dep).max()), "params": {k: C[k] for k in ("w0", "a", "rho", "gamma")}}
H0 = V.H_daily(C, w_dep); T0 = tier(H0); M0 = Hm(H0); W0 = win30(H0)
for name, w in RULES.items():
    H = V.H_daily(C, w); T = tier(H); Mx = Hm(H); W = win30(H); ext = V.external(C, L, V.S_daily(C, w))
    rep = L["rep"].copy(); rep["h"] = [float(H[(dates >= d0) & (dates <= d1), cidx[c_]].max()) if c_ in cidx and ((dates >= d0) & (dates <= d1)).any() else np.nan for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["h", "ratio"])
    pos = (M0 >= 1) | (Mx >= 1); pw = (W0 >= 1) | (W >= 1)
    out[name] = {
        "detection": {"auc_H_all_county_days": round(V.auc(H.ravel(), yTC.ravel()), 4), "auc_wind_all_county_days": round(V.auc(w.ravel(), yTC.ravel()), 4),
                      "auc_H_on_days_with_a_storm_near_florida": round(V.auc(H[storm_any].ravel(), yTC[storm_any].ravel()), 4), "auc_H_within_3_days_of_a_storm": round(V.auc(H[pm3].ravel(), yTC[pm3].ravel()), 4)},
        "external_through_S": ext, "ufifas_concord_H_window_max": V.concord(rr.h.values, rr.ratio.values),
        "county_days_by_tier": {n_: int((T == k).sum()) for k, n_ in enumerate(["baseline", "elevated", "likely", "severe"])},
        "cyclone_share_of_county_days_by_tier": {n_: (round(float(yTC[T == k].mean()), 3) if (T == k).any() else None) for k, n_ in enumerate(["baseline", "elevated", "likely", "severe"])},
        "vs_deployed_daily": {"county_days_with_another_tier": int((T != T0).sum()), "of_those_lower_than_deployed": int((T < T0).sum()), "of_those_higher_than_deployed": int((T > T0).sum()),
                              "deployed_days_at_or_above_elevated": int((T0 >= 1).sum()), "of_which_keep_their_tier": int(((T0 >= 1) & (T == T0)).sum())},
        "vs_deployed_county_month_max": {"spearman_all": round(float(spearmanr(M0.ravel(), Mx.ravel())[0]), 4), "spearman_where_either_ge_1": round(float(spearmanr(M0[pos], Mx[pos])[0]), 4),
                                         "n_either_ge_1": int(pos.sum()), "same_tier_where_either_ge_1": round(float((tier(M0)[pos] == tier(Mx)[pos]).mean()), 4),
                                         "median_abs_diff_where_either_ge_1": round(float(np.median(np.abs(M0[pos] - Mx[pos]))), 4), "n_ge_1": [int((M0 >= 1).sum()), int((Mx >= 1).sum())], "n_ge_2": [int((M0 >= 2).sum()), int((Mx >= 2).sum())], "n_ge_4": [int((M0 >= 4).sum()), int((Mx >= 4).sum())]},
        "vs_deployed_30_day_max": {"county_days_where_either_ge_1": int(pw.sum()), "same_tier_there": round(float((tier(W0)[pw] == tier(W)[pw]).mean()), 4), "spearman_there": round(float(spearmanr(W0[pw], W[pw])[0]), 4)}}
    print(name, json.dumps(out[name]["detection"]), json.dumps(ext))
json.dump(out, open(HERE / "results.json", "w"), indent=1); print("DONE")
