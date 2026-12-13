import json, numpy as np, pandas as pd, itertools
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02"); AA = M / "AA_noaa_stormevents"
src = open(HERE / "fit_new_S.py").read(); exec(src.split("# ---------- model")[0])   # panel p (has r = daily-max rain mm of month, w = HURDAT p90, phi, R, r_t, g, wt, d_w)
p["storm"] = (p.w > 0).astype(float)
def citrus_curve(doy):
    d = np.asarray(doy, float); out = np.ones_like(d)
    jul1, oct1, jun1 = 182, 274, 152
    out = np.where((d >= jul1) & (d < oct1), 0.4 + 0.6 * (d - jul1) / (oct1 - jul1), out)
    out = np.where((d >= jun1) & (d < jul1), 1.0 - 0.6 * (d - jun1) / (jul1 - jun1), out)
    return out
mid_doy = pd.to_datetime(p.loss_ym + "-15").dt.dayofyear.values; p["phi_cit"] = np.where(p.group == "citrus", citrus_curve(mid_doy), p.phi)
def unpack(x): return np.exp(x[:8]), np.exp(x[8]), x[9], 10 + 15 / (1 + np.exp(-x[10])), np.exp(x[11]), np.exp(x[12]), 20 + 80 / (1 + np.exp(-x[13]))
def eta(x, df, phicol="phi", use_rain=True):
    th, gamma, a, w0, rho, c, r0 = unpack(x); R = (np.maximum(df.w.values - w0, 0) / 15) ** rho; Rr = np.maximum(df.r.values - r0, 0) / 50 * df.storm.values
    return th[df.g.values] * df[phicol].values ** gamma * (R * np.exp(a * df.r_t.values) + (c * Rr if use_rain else 0))
def S_of(x, df, **k): return 1 - np.exp(-eta(x, df, **k))
def loss(x, df, **k): return float(np.sum(df.wt.values * (df.d_w.values - S_of(x, df, **k)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
X0 = np.r_[np.full(8, np.log(0.15)), np.log(0.45), 0.2, 0.0, np.log(1.6), np.log(0.1), 0.0]
def fit(df, x0=None, **k): return minimize(loss, X0 if x0 is None else x0, args=(df,), method="L-BFGS-B", options={"maxiter": 1000}, **({"kwargs": k} if False else {})).x if not k else minimize(lambda x: loss(x, df, **k), X0 if x0 is None else x0, method="L-BFGS-B", options={"maxiter": 1000}).x
def metrics(df, pred):
    st = df.w >= 18; sp = spearmanr(pred[st], df.d_w[st])[0]; ratio = float((pred[st] * df.liability[st]).sum() / (df.d_w[st] * df.liability[st]).sum())
    bins = pd.cut(df.w, [18, 25, 33, 42, 100], right=False); cal = {str(b): round(float((pred[m] * df.liability[m]).sum() / max((df.d_w[m] * df.liability[m]).sum(), 1)), 2) for b, m in df.groupby(bins, observed=True).indices.items() for m in [np.array(m)]}
    cit = st & (df.group == "citrus"); return {"storm_spearman": round(float(sp), 3), "storm_pooled_ratio": round(ratio, 3), "dose_bin_ratio": cal, "citrus_ratio": round(float((pred[cit] * df.liability[cit]).sum() / (df.d_w[cit] * df.liability[cit]).sum()), 2), "citrus_storm_spearman": round(float(spearmanr(pred[cit], df.d_w[cit])[0]), 3)}
def loyo(df, **k):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = df.year != yr, df.year == yr; x = fit(df[tr], **k); pred[te.values] = S_of(x, df[te], **k)
    return pred
out = {}
for name, k in {"v3": {}, "v3_citrus_curve": {"phicol": "phi_cit"}, "v2_ref_no_rain_dose": {"use_rain": False}}.items():
    pr = loyo(p, **k); out[name] = metrics(p, pr); print(name, out[name])
xf = fit(p); th, gamma, a, w0, rho, c, r0 = unpack(xf); out["v3_params"] = {"theta": {g: round(float(th[i]), 4) for i, g in enumerate(GROUPS)}, "gamma": round(float(gamma), 3), "a": round(float(a), 3), "w0": round(float(w0), 2), "rho": round(float(rho), 3), "c": round(float(c), 4), "r0_mm": round(float(r0), 1)}
xc = fit(p, phicol="phi_cit"); out["v3_citrus_curve_params"] = {k_: v for k_, v in zip(["gamma", "a", "w0", "rho", "c", "r0_mm"], [round(float(v), 3) for v in unpack(xc)[1:]])}
print("v3 params", out["v3_params"])
rng = np.random.default_rng(0); null = []
for i in range(100):
    pa = p.copy(); perm = pa.groupby("county_code").r.transform(lambda s: rng.permutation(s.values)); pa["r"] = perm; pa["r_t"] = (np.log1p(pa.r) - np.log1p(p.r).mean()) / np.log1p(p.r).std(); null.append(unpack(fit(pa, x0=xf))[5])
out["perm_c"] = {"c_obs": round(float(c), 4), "null_p95": round(float(np.quantile(null, 0.95)), 4), "p": float((np.array(null) >= c).mean())}; print("perm c", out["perm_c"])
# ---------- daily product + external checks for v3 and v3_citrus_curve
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); V = z["values"]
keep = (dates >= "2004-01-01") & (dates <= "2024-12-31"); dates = dates[keep]; w_era = np.nan_to_num(V[keep][..., 0]); rain = np.nan_to_num(V[keep][..., 1])
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["day"] = pd.to_datetime(S_st.closest_time).dt.normalize()
w_h = np.zeros_like(w_era); didx = {d: i for i, d in enumerate(dates)}; cidx = {c_: i for i, c_ in enumerate(cs)}
for _, rr_ in S_st.iterrows():
    if rr_.day in didx and rr_.county_code in cidx:
        for off in (-1, 0, 1):
            t = didx[rr_.day] + off
            if 0 <= t < len(dates): w_h[t, cidx[rr_.county_code]] = max(w_h[t, cidx[rr_.county_code]], rr_.w_h_p90)
w_day = np.maximum(w_h, w_era); storm_day = (w_h > 0).astype(float); mu, sd = np.log1p(p.r).mean(), np.log1p(p.r).std(); r_t = (np.log1p(rain) - mu) / sd
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = dates.dayofyear.values.clip(1, 365)
def daily(x, citrus_curve_on):
    th, gamma, a, w0, rho, c, r0 = unpack(x); R = (np.maximum(w_day - w0, 0) / 15) ** rho; Rr = np.maximum(rain - r0, 0) / 50 * storm_day; out_ = {}
    for i, g in enumerate(GROUPS):
        phi = (citrus_curve(doy) if (g == "citrus" and citrus_curve_on) else ph[g].values[doy - 1])[:, None].clip(0.02, 1)
        out_[g] = 1 - np.exp(-th[i] * phi ** gamma * (R * np.exp(a * r_t) + c * Rr))
    return np.stack([out_[g] for g in GROUPS], axis=-1)
Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3)
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3)
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}; exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA); yTC = nsAA["labels"]["TC"].ravel()
def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3) if n else None
def wmax(arr, c_, d0, d1):
    m = (dates >= d0) & (dates <= d1); return float(arr[m, cidx[c_]].max()) if c_ in cidx and m.any() else np.nan
for name, x, cc in (("v3", xf, False), ("v3_citrus_curve", xc, True)):
    Sd = daily(x, cc); np.savez_compressed(HERE / f"daily_S_storm_{name}_2004_2024.npz", dates=dates.strftime("%Y-%m-%d").values, counties=np.array(cs), groups=np.array(GROUPS), S=Sd.astype("float32"))
    Gc["s"] = [wmax(Sd[..., GROUPS.index("citrus")], c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    rep["s"] = [wmax(Sd.max(axis=-1), c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    out[name + "_external"] = {"nass_spearman": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "nass_median_ratio_S/kappa_to_dprod": round(float(np.median(((gg.s / 1.65) / gg.d_prod_obs.clip(lower=0.01))[gg.s > 0.05])), 2),
        "ufifas_cross_event_concord": concord(rr.s.values, rr.ratio.values), "ufifas_cross_event_spearman": round(float(spearmanr(rr.s, rr.ratio)[0]), 3), "ufifas_by_event": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in rr.groupby("event")}, "stormevents_TC_auc": round(auc(Sd.max(axis=-1).ravel(), yTC), 3)}
    print(name, "external", out[name + "_external"])
json.dump(out, open(HERE / "fit_results_v3.json", "w"), indent=1, default=float); print("DONE")
