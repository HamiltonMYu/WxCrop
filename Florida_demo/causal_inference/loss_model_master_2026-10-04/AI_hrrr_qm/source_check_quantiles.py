"""HRRR county p90 / p95 / max as the storm-day wind source inside S (v2 params), on the sampled days; compared with HURDAT rule, HRRR mean, ERA5. Gust->sustained /1.3 applied to all HRRR variants."""
import json, glob, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02")
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(AH / "final_results.json"))["final_params"]; th = np.array([P["theta"][g] for g in GROUPS]); gamma, a, w0, rho = P["gamma"], P["a_rain"], P["w0_ms"], P["rho"]
recs = [json.load(open(f)) for f in sorted(glob.glob(str(HERE / "daily_q/*.json")))]; recs = [r for r in recs if r["n_hours"] >= 20]
zn = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); cs = list(zn["counties"]); w_rule = pd.DataFrame(zn["w_day"], index=dn, columns=cs); r_t = pd.DataFrame(zn["r_t"], index=dn, columns=cs)
Q = {k: pd.DataFrame({r["date"]: {c: (r["q"][c][k] if r["q"].get(c) else np.nan) for c in cs} for r in recs}).T for k in ("mean", "p90", "p95", "max")}
for k in Q: Q[k].index = pd.to_datetime(Q[k].index); Q[k] = Q[k].sort_index()
days = Q["p90"].index.intersection(dn); print("days", len(days))
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["day"] = pd.to_datetime(S_st.closest_time).dt.normalize()
w_h = pd.DataFrame(0.0, index=dn, columns=cs)
for _, r_ in S_st.iterrows():
    for off in (-1, 0, 1):
        d = r_.day + pd.Timedelta(days=off)
        if d in w_h.index and r_.county_code in w_h.columns: w_h.loc[d, r_.county_code] = max(w_h.loc[d, r_.county_code], r_.w_h_p90)
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = days.dayofyear.values.clip(1, 365)
def S_from(W):
    R = (np.maximum(W - w0, 0) / 15) ** rho; Rt = r_t.loc[days].values
    return np.stack([1 - np.exp(-th[i] * ph[g].values[doy - 1][:, None].clip(0.02, 1) ** gamma * R * np.exp(a * Rt)) for i, g in enumerate(GROUPS)], axis=-1)
hh = w_h.loc[days].values
SOURCES = {"hurdat_rule": w_rule.loc[days].values, "hrrr_mean/1.3": Q["mean"].loc[days].fillna(0).values / 1.3, "hrrr_p90/1.3": Q["p90"].loc[days].fillna(0).values / 1.3, "hrrr_p95/1.3": Q["p95"].loc[days].fillna(0).values / 1.3, "hrrr_max/1.3": Q["max"].loc[days].fillna(0).values / 1.3,
           "hurdat_storm_else_hrrr_p90/1.3": np.where(hh > 0, hh, Q["p90"].loc[days].fillna(0).values / 1.3), "max(hurdat, hrrr_p95/1.3)": np.maximum(hh, Q["p95"].loc[days].fillna(0).values / 1.3)}
m = hh >= 18; print("storm cells: HURDAT p90 median %.1f | HRRR p90/1.3 median %.1f | HRRR p95/1.3 %.1f | Spearman(HURDAT, HRRR p90) %.2f" % (np.median(hh[m]), np.median(SOURCES["hrrr_p90/1.3"][m]), np.median(SOURCES["hrrr_p95/1.3"][m]), spearmanr(hh[m], SOURCES["hrrr_p90/1.3"][m])[0]))
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3)
Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3); Gc = Gc[Gc.season_end_year >= 2017]
cidx = {c: i for i, c in enumerate(cs)}
def wmax(Sd, c, d0, d1):
    mm = (days >= d0) & (days <= d1); return float(Sd[mm, cidx[c]].max()) if c in cidx and mm.any() else np.nan
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3) if n else None
out = {}
for name, W in SOURCES.items():
    Sd = S_from(W); Sm = Sd.max(axis=-1)
    rep["s"] = [wmax(Sm, c, d0, d1) for c, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    Gc["s"] = [wmax(Sd[..., 0], c, f"{y-1}-06-01", f"{y-1}-11-30") for c, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    out[name] = {"ufifas_concord": concord(rr.s.values, rr.ratio.values), "ufifas_spearman": round(float(spearmanr(rr.s, rr.ratio)[0]), 3), "by_event": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in rr.groupby("event")}, "nass_2017plus": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3)}
    print(name, out[name])
json.dump(out, open(HERE / "source_check_quantiles.json", "w"), indent=1, default=float); print("DONE")
