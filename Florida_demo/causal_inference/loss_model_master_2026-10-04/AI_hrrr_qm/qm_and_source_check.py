"""(1) Quantile mapping HRRR county gust -> ERA5 county gust scale (per county + pooled). (2) HRRR as the wind source inside S_storm on the sampled storm windows: UF/IFAS 2022-2024 events and NASS seasons 2017+, vs HURDAT rule and ERA5, on identical sampled days."""
import json, glob, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02")
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
recs = [json.load(open(f)) for f in sorted(glob.glob(str(HERE / "daily/*.json")))]
H = pd.DataFrame({r["date"]: r["county_mean_gust"] for r in recs if r["n_hours"] >= 20}).T; H.index = pd.to_datetime(H.index); H = H.sort_index()
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); E = pd.DataFrame(np.nan_to_num(z["values"][..., 0]), index=dates, columns=cs)
H = H.reindex(columns=cs); common = H.index.intersection(E.index); H, Ec = H.loc[common], E.loc[common]
print("sampled days with >=20 HRRR hours:", len(H))
out = {"n_days": int(len(H))}
qs = [0.5, 0.75, 0.9, 0.95, 0.99]; hv, ev = H.values.ravel(), Ec.values.ravel(); ok = np.isfinite(hv) & np.isfinite(ev)
out["pooled"] = {"spearman": round(float(spearmanr(hv[ok], ev[ok])[0]), 3), "ratio_HRRR_over_ERA5_at_quantile": {str(q): round(float(np.quantile(hv[ok], q) / np.quantile(ev[ok], q)), 3) for q in qs}}
print("pooled", out["pooled"])
qgrid = np.linspace(0.01, 0.99, 99); qm = {}
for c in cs:
    h, e = H[c].values, Ec[c].values; m = np.isfinite(h) & np.isfinite(e)
    if m.sum() < 100: continue
    qm[c] = {"hrrr_q": np.quantile(h[m], qgrid).round(2).tolist(), "era5_q": np.quantile(e[m], qgrid).round(2).tolist(), "n": int(m.sum()), "spearman": round(float(spearmanr(h[m], e[m])[0]), 3), "ratio_q95": round(float(np.quantile(h[m], 0.95) / np.quantile(e[m], 0.95)), 3)}
json.dump({"quantile_grid": qgrid.round(2).tolist(), "by_county": qm, "pooled_hrrr_q": np.quantile(hv[ok], qgrid).round(2).tolist(), "pooled_era5_q": np.quantile(ev[ok], qgrid).round(2).tolist()}, open(HERE / "hrrr_to_era5_quantile_map.json", "w"))
out["by_county_ratio_q95"] = {"median": round(float(np.median([v["ratio_q95"] for v in qm.values()])), 3), "min": round(float(min(v["ratio_q95"] for v in qm.values())), 3), "max": round(float(max(v["ratio_q95"] for v in qm.values())), 3), "n_counties": len(qm)}
out["by_county_spearman_median"] = round(float(np.median([v["spearman"] for v in qm.values()])), 3); print("county q95 ratio", out["by_county_ratio_q95"], "spearman median", out["by_county_spearman_median"])
# ---------- HRRR as wind source in S on sampled days
P = json.load(open(AH / "final_results.json"))["final_params"]; th = np.array([P["theta"][g] for g in GROUPS]); gamma, a, w0, rho = P["gamma"], P["a_rain"], P["w0_ms"], P["rho"]; mu, sd = P["r_standardization"]["mean_log1p_rmax"], P["r_standardization"]["sd_log1p_rmax"]
zn = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); w_rule = pd.DataFrame(zn["w_day"], index=dn, columns=cs); r_t = pd.DataFrame(zn["r_t"], index=dn, columns=cs)
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["day"] = pd.to_datetime(S_st.closest_time).dt.normalize()
w_h = pd.DataFrame(0.0, index=dn, columns=cs)
for _, r_ in S_st.iterrows():
    for off in (-1, 0, 1):
        d = r_.day + pd.Timedelta(days=off)
        if d in w_h.index and r_.county_code in w_h.columns: w_h.loc[d, r_.county_code] = max(w_h.loc[d, r_.county_code], r_.w_h_p90)
days = H.index; ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = days.dayofyear.values.clip(1, 365)
def S_from(wdf):
    W = wdf.loc[days].values; R = (np.maximum(W - w0, 0) / 15) ** rho; Rt = r_t.loc[days].values
    return np.stack([1 - np.exp(-th[i] * ph[g].values[doy - 1][:, None].clip(0.02, 1) ** gamma * R * np.exp(a * Rt)) for i, g in enumerate(GROUPS)], axis=-1)
SOURCES = {"hurdat_rule_current": w_rule, "era5_gust_only": Ec, "hrrr_gust_only": H.fillna(0), "hrrr_gust_div1.3": H.fillna(0) / 1.3, "hurdat_storm_else_hrrr_div1.3": pd.DataFrame(np.where(w_h.loc[days].values > 0, w_h.loc[days].values, H.fillna(0).values / 1.3), index=days, columns=cs), "max_hurdat_hrrr_div1.3": pd.DataFrame(np.maximum(w_h.loc[days].values, H.fillna(0).values / 1.3), index=days, columns=cs)}
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3)
Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3); Gc = Gc[Gc.season_end_year >= 2017]
cidx = {c: i for i, c in enumerate(cs)}; didx = {d: i for i, d in enumerate(days)}
def wmax(Sd, c, d0, d1):
    m = (days >= d0) & (days <= d1); return float(Sd[m, cidx[c]].max()) if c in cidx and m.any() else np.nan
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3) if n else None
out["source_check"] = {}
for name, wdf in SOURCES.items():
    Sd = S_from(wdf); Sm = Sd.max(axis=-1)
    rep["s"] = [wmax(Sm, c, d0, d1) for c, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    Gc["s"] = [wmax(Sd[..., 0], c, f"{y-1}-06-01", f"{y-1}-11-30") for c, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    out["source_check"][name] = {"ufifas_concord": concord(rr.s.values, rr.ratio.values), "ufifas_spearman": round(float(spearmanr(rr.s, rr.ratio)[0]), 3), "by_event": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in rr.groupby("event")}, "nass_2017plus_spearman": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "nass_n": int(len(gg))}
    print(name, out["source_check"][name])
json.dump(out, open(HERE / "qm_and_source_check.json", "w"), indent=1, default=float); print("DONE")
