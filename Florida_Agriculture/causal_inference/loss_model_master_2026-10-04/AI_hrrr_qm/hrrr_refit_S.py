"""Can an HRRR-based S be recalibrated to give usable percentages (degraded real-time path)? Refit S (rho=2 form) on the 2016-2024 FL panel with HRRR county p90/1.3 month-max as wind, LOYO by year; compare with HURDAT-based v2.1 on the same rows and on NASS 2017+ / UF/IFAS."""
import json, glob, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; IP = M / "_inputs"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
src = open(AH / "fit_new_S.py").read(); exec(src.split("# ---------- model")[0])   # panel p
recs = [json.load(open(f)) for f in sorted(glob.glob(str(HERE / "daily_q/*.json")))]; recs = [r for r in recs if r["n_hours"] >= 20]
Hq = pd.DataFrame({r["date"]: {str(c).zfill(3): (v["p90"] if v else np.nan) for c, v in r["q"].items()} for r in recs}).T; Hq.index = pd.to_datetime(Hq.index); Hq.columns = [str(c).zfill(3) for c in Hq.columns]
hm = (Hq / 1.3).resample("MS").max(); hm.index = hm.index.strftime("%Y-%m"); hm = hm.stack().rename("w_hrrr").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"})
q = p[p.year >= 2016].merge(hm, on=["county_code", "loss_ym"], how="inner").dropna(subset=["w_hrrr"]).reset_index(drop=True).copy(); q["w_hurdat"] = q.w; print("w_hrrr stats", q.w_hrrr.describe().round(1).to_dict()); print("2016-2024 rows with HRRR", len(q), "storm rows (HURDAT>=18)", int((q.w_hurdat >= 18).sum()))
def unpack(x): return np.exp(x[:8]), np.exp(x[8]), x[9], 25 / (1 + np.exp(-x[10]))
def S_of(x, df, wcol):
    th, gamma, a, w0 = unpack(x); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * (np.maximum(df[wcol].values - w0, 0) / 15) ** 2 * np.exp(a * df.r_t.values))
def loss(x, df, wcol): return float(np.sum(df.wt.values * (df.d_w.values - S_of(x, df, wcol)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
X0 = np.r_[np.full(8, np.log(0.08)), np.log(0.43), 0.22, -2.5]   # w0 starts near 2 m/s so HRRR winds are inside the active range
def fit(df, wcol): return minimize(loss, X0, args=(df, wcol), method="L-BFGS-B", options={"maxiter": 800}).x
def metrics(df, pred, wcol):
    st = df.w_hurdat >= 18; bins = pd.cut(df.w_hurdat, [18, 25, 33, 42, 100], right=False)
    cal = {str(b): round(float((pred[m] * df.liability[m]).sum() / max((df.d_w[m] * df.liability[m]).sum(), 1)), 2) for b, m in df.groupby(bins, observed=True).indices.items() for m in [np.array(m)]}
    return {"storm_spearman": round(float(spearmanr(pred[st], df.d_w[st])[0]), 3), "ratio": round(float((pred[st] * df.liability[st]).sum() / (df.d_w[st] * df.liability[st]).sum()), 3), "bins_by_hurdat_dose": cal}
out = {}
for name, wcol in (("HRRR_p90_refit", "w_hrrr"), ("HURDAT_refit_same_rows", "w_hurdat")):
    pred = np.full(len(q), np.nan)
    for yr in sorted(q.year.unique()):
        tr, te = q.year != yr, q.year == yr; x = fit(q[tr], wcol); pred[te.values] = S_of(x, q[te], wcol)
    xf = fit(q, wcol); th, gamma, a, w0 = unpack(xf); out[name] = {"loyo": metrics(q, pred, wcol), "params": {"w0": round(float(w0), 2), "a": round(float(a), 3), "gamma": round(float(gamma), 3), "theta": {g: round(float(th[i]), 4) for i, g in enumerate(GROUPS)}}}
    if wcol == "w_hrrr":
        json.dump({"wind_source": "HRRR county p90 daily-max gust / 1.3 (3 km analyses)", "fit_rows": int(len(q)), "years": "2016-2024", "theta": out[name]["params"]["theta"], "gamma": out[name]["params"]["gamma"], "a_rain": out[name]["params"]["a"], "w0_ms": out[name]["params"]["w0"], "rho": 2.0,
                   "r_standardization": {"mean_log1p_rmax": float(np.log1p(p.r).mean()), "sd_log1p_rmax": float(np.log1p(p.r).std())}, "status": "degraded real-time path (no NHC track): LOYO storm Spearman %.3f; see AI README §4" % out[name]["loyo"]["storm_spearman"]}, open(AH / "hrrr_params_v21.json", "w"), indent=1)
    # external: NASS 2017+ citrus and UF/IFAS using daily HRRR p90/1.3 (sampled days) -> daily S with these params
    days = Hq.index; Wd = (Hq.loc[days] / 1.3).fillna(0).values if wcol == "w_hrrr" else None
    out[name]["note"] = "external checks below use sampled HRRR days (storm windows fully sampled)"
    print(name, out[name])
# external for HRRR-refit params vs v2.1 HURDAT params, both on sampled days
zn = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); cs = list(zn["counties"]); cidx = {c: i for i, c in enumerate(cs)}; r_t_d = pd.DataFrame(zn["r_t"], index=dn, columns=cs); wv21 = pd.DataFrame(zn["w_day"], index=dn, columns=cs)
P21 = json.load(open(AH / "final_results.json"))["final_params"]; ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv")
days = Hq.index.intersection(dn); doy = days.dayofyear.values.clip(1, 365)
def daily_S(th, gamma, a, w0, W):
    R = (np.maximum(W - w0, 0) / 15) ** 2; Rt = r_t_d.loc[days].values
    return np.stack([1 - np.exp(-th[i] * ph[g].values[doy - 1][:, None].clip(0.02, 1) ** gamma * R * np.exp(a * Rt)) for i, g in enumerate(GROUPS)], axis=-1)
xh = fit(q, "w_hrrr"); thh, gh, ah, w0h = unpack(xh)
Sh = daily_S(thh, gh, ah, w0h, (Hq.loc[days].reindex(columns=cs) / 1.3).fillna(0).values); S21 = daily_S(np.array([P21["theta"][g] for g in GROUPS]), P21["gamma"], P21["a_rain"], P21["w0_ms"], wv21.loc[days].values)
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3)
Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3); Gc = Gc[Gc.season_end_year >= 2017]
def wmax(Sd, c, d0, d1):
    m = (days >= d0) & (days <= d1); return float(Sd[m, cidx[c]].max()) if c in cidx and m.any() else np.nan
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3)
for name, Sd in (("HRRR_refit", Sh), ("HURDAT_v2.1", S21)):
    rep["s"] = [wmax(Sd.max(axis=-1), c, d0, d1) for c, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    Gc["s"] = [wmax(Sd[..., 0], c, f"{y-1}-06-01", f"{y-1}-11-30") for c, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    out[name + "_external"] = {"ufifas_concord": concord(rr.s.values, rr.ratio.values), "by_event": {ev: round(float(spearmanr(g_.s, g_.ratio)[0]), 2) for ev, g_ in rr.groupby("event")}, "nass_2017plus": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "nass_median_ratio_S/kappa_to_dprod": round(float(np.median(((gg.s / 1.65) / gg.d_prod_obs.clip(lower=0.01))[gg.s > 0.05])), 2) if (gg.s > 0.05).sum() else None}
    print(name, out[name + "_external"])
json.dump(out, open(HERE / "hrrr_refit_S.json", "w"), indent=1, default=float); print("DONE")
