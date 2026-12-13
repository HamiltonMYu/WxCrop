"""Wind-source comparison for the daily S (v2 parameters fixed): HURDAT parametric county p90 vs ERA5 daily max gust vs their max (current) vs their mean. External labels + RMA month-max Spearman."""
import json, numpy as np, pandas as pd, itertools
from pathlib import Path
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02"); AA = M / "AA_noaa_stormevents"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(HERE / "final_results.json"))["final_params"]; th = np.array([P["theta"][g] for g in GROUPS]); gamma, a, w0, rho = P["gamma"], P["a_rain"], P["w0_ms"], P["rho"]; mu, sd = P["r_standardization"]["mean_log1p_rmax"], P["r_standardization"]["sd_log1p_rmax"]
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); V = z["values"]
keep = (dates >= "2004-01-01") & (dates <= "2024-12-31"); dates = dates[keep]; w_era = np.nan_to_num(V[keep][..., 0]); rain = np.nan_to_num(V[keep][..., 1]); r_t = (np.log1p(rain) - mu) / sd
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["day"] = pd.to_datetime(S_st.closest_time).dt.normalize()
w_h = np.zeros_like(w_era); didx = {d: i for i, d in enumerate(dates)}; cidx = {c: i for i, c in enumerate(cs)}
for _, r_ in S_st.iterrows():
    if r_.day in didx and r_.county_code in cidx:
        for off in (-1, 0, 1):
            t = didx[r_.day] + off
            if 0 <= t < len(dates): w_h[t, cidx[r_.county_code]] = max(w_h[t, cidx[r_.county_code]], r_.w_h_p90)
# ERA5 gust vs HURDAT on storm days: scale check
m = w_h >= 18; print("storm cells (HURDAT>=18): n", int(m.sum()), " median HURDAT", round(float(np.median(w_h[m])), 1), " median ERA5 gust", round(float(np.median(w_era[m])), 1), " Spearman", round(float(spearmanr(w_h[m], w_era[m])[0]), 3))
k = float(np.median(w_h[m]) / np.median(w_era[m]))
g1 = (w_h > 0); g3 = g1.copy()
for off in range(-3, 4): g3 = g3 | np.roll(g1, off, axis=0)
anyday = (w_h > 0).any(axis=1)[:, None]   # a storm affects some FL county that day
SOURCES = {"hurdat_priority_pm1": np.where(g1, w_h, w_era), "hurdat_priority_pm3": np.where(g3, w_h, np.where(np.roll(g1, 0, axis=0), w_h, w_era) * (~g3) + w_h * g3), "hurdat_on_storm_days_statewide": np.where(anyday, w_h, w_era), "hurdat_only": w_h, "era5_only": w_era, "max_current": np.maximum(w_h, w_era), "mean_where_both": np.where(w_h > 0, 0.5 * (w_h + w_era), w_era), "era5_scaled_k": w_era * k, "geo_mean_where_both": np.where(w_h > 0, np.sqrt(w_h * w_era), w_era)}
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = dates.dayofyear.values.clip(1, 365)
def daily(w_day):
    R = (np.maximum(w_day - w0, 0) / 15) ** rho; return np.stack([1 - np.exp(-th[i] * ph[g].values[doy - 1][:, None].clip(0.02, 1) ** gamma * R * np.exp(a * r_t)) for i, g in enumerate(GROUPS)], axis=-1)
Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3)
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3)
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}; exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA); yTC = nsAA["labels"]["TC"].ravel()
panel = pd.read_csv(M / "AB_did_causal/panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); panel["county_code"] = panel.county_code.str.zfill(3)
def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3) if n else None
def wmax(arr, c_, d0, d1):
    mm = (dates >= d0) & (dates <= d1); return float(arr[mm, cidx[c_]].max()) if c_ in cidx and mm.any() else np.nan
out = {"scale_k_hurdat_over_era5_on_storm_cells": round(k, 2)}
for name, wsrc in SOURCES.items():
    Sd = daily(wsrc)
    Gc["s"] = [wmax(Sd[..., 0], c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    rep["s"] = [wmax(Sd.max(axis=-1), c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    rows = []
    for i, g in enumerate(GROUPS):
        mth = pd.DataFrame(Sd[..., i], index=dates, columns=cs).resample("MS").max(); mth.index = mth.index.strftime("%Y-%m"); mm = mth.stack().rename("s").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"}); mm["group"] = g; rows.append(mm)
    pv = panel.merge(pd.concat(rows), on=["county_code", "loss_ym", "group"], how="left"); st = pv.w >= 18
    out[name] = {"rma_storm_spearman": round(float(spearmanr(pv.s[st], pv.d_w[st], nan_policy="omit")[0]), 3), "rma_storm_ratio": round(float((pv.s[st] * pv.liability[st]).sum() / (pv.d_w[st] * pv.liability[st]).sum()), 3),
                 "nass": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "ufifas_concord": concord(rr.s.values, rr.ratio.values), "ufifas_by_event": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in rr.groupby("event")}, "TC_auc": round(auc(Sd.max(axis=-1).ravel(), yTC), 3)}
    print(name, out[name])
json.dump(out, open(HERE / "wind_source_check_2.json", "w"), indent=1, default=float); print("DONE")
