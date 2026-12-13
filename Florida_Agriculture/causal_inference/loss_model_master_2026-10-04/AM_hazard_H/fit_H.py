import json, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02"); AA = M / "AA_noaa_stormevents"
src = open(AH / "fit_new_S.py").read(); exec(src.split("# ---------- model")[0])   # panel p: w, r, r_t, phi, g, d_w, liability, year, wt
p["storm"] = (p.w > 0).astype(float)
CANDS = {"H1_wind_only": dict(rain="none", rho=None, w0=None), "H2_wind_x_rain": dict(rain="mult", rho=None, w0=None), "H3_wind_plus_rain": dict(rain="add", rho=None, w0=None),
         "H4_pressure": dict(rain="mult", rho=2.0, w0=None), "H5_ts_threshold": dict(rain="mult", rho=None, w0=18.0), "H6_cubic_power": dict(rain="mult", rho=3.0, w0=None)}
def unpack(x, cfg):
    th = np.exp(x[:8]); gamma = np.exp(x[8]); a = x[9]; w0 = cfg["w0"] if cfg["w0"] is not None else 10 + 15 / (1 + np.exp(-x[10])); rho = cfg["rho"] if cfg["rho"] is not None else np.exp(x[11]); c = np.exp(x[12]); r0 = 20 + 80 / (1 + np.exp(-x[13]))
    return th, gamma, a, w0, rho, c, r0
def Hcore(x, cfg, w, r_t, r, storm):
    th, gamma, a, w0, rho, c, r0 = unpack(x, cfg); R = (np.maximum(w - w0, 0) / 15) ** rho
    if cfg["rain"] == "none": return R
    if cfg["rain"] == "mult": return R * np.exp(a * r_t)
    return R + c * np.maximum(r - r0, 0) / 50 * storm
def S_of(x, cfg, df):
    th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * Hcore(x, cfg, df.w.values, df.r_t.values, df.r.values, df.storm.values))
def loss(x, cfg, df): return float(np.sum(df.wt.values * (df.d_w.values - S_of(x, cfg, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
X0 = np.r_[np.full(8, np.log(0.15)), np.log(0.45), 0.2, 0.0, np.log(1.6), np.log(0.1), 0.0]
def fit(df, cfg, x0=None): return minimize(loss, X0 if x0 is None else x0, args=(cfg, df), method="L-BFGS-B", options={"maxiter": 800}).x
def metrics(df, pred):
    st = df.w >= 18; bins = pd.cut(df.w, [18, 25, 33, 42, 100], right=False)
    cal = {str(b): round(float((pred[m] * df.liability[m]).sum() / max((df.d_w[m] * df.liability[m]).sum(), 1)), 2) for b, m in df.groupby(bins, observed=True).indices.items() for m in [np.array(m)]}
    return {"storm_spearman": round(float(spearmanr(pred[st], df.d_w[st])[0]), 3), "ratio": round(float((pred[st] * df.liability[st]).sum() / (df.d_w[st] * df.liability[st]).sum()), 3), "bins": cal}
# daily inputs for crop-free external checks
zn = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); cs = list(zn["counties"]); w_day = zn["w_day"].astype(float); r_t_day = zn["r_t"].astype(float)
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); keep = (dz >= "2004-01-01") & (dz <= "2024-12-31"); rain_day = np.nan_to_num(z["values"][keep][..., 1])
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["day"] = pd.to_datetime(S_st.closest_time).dt.normalize()
didx = {d: i for i, d in enumerate(dn)}; cidx = {c: i for i, c in enumerate(cs)}; storm_day = np.zeros_like(w_day)
for _, r_ in S_st.iterrows():
    if r_.day in didx and r_.county_code in cidx:
        for off in (-1, 0, 1):
            t = didx[r_.day] + off
            if 0 <= t < len(dn): storm_day[t, cidx[r_.county_code]] = 1
if "storm_day" in zn.files: storm_day = zn["storm_day"].astype(float)   # 2026-12-09: the per-day table carries its own storm-day mask (a county-day with a best-track field)
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}; exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA); yTC = nsAA["labels"]["TC"].ravel()
def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3)
Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3)
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = dn.dayofyear.values.clip(1, 365)
def wmax(arr, c, d0, d1):
    m = (dn >= d0) & (dn <= d1); return float(arr[m, cidx[c]].max()) if c in cidx and m.any() else np.nan
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3)
out = {}
for name, cfg in CANDS.items():
    pred = np.full(len(p), np.nan)
    for yr in sorted(p.year.unique()):
        tr, te = p.year != yr, p.year == yr; x = fit(p[tr], cfg); pred[te.values] = S_of(x, cfg, p[te])
    xf = fit(p, cfg); th, gamma, a, w0, rho, c, r0 = unpack(xf, cfg)
    Hd = Hcore(xf, cfg, w_day, r_t_day, rain_day, storm_day)
    rep["h"] = [wmax(Hd, c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["h", "ratio"])
    Sc = 1 - np.exp(-th[0] * ph["citrus"].values[doy - 1][:, None].clip(0.02, 1) ** gamma * Hd); Gc["s"] = [wmax(Sc, c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    res = {"rma_loyo": metrics(p, pred), "params": {"w0": round(float(w0), 2), "rho": round(float(rho), 3), "a": round(float(a), 3), "c": round(float(c), 4), "r0": round(float(r0), 1), "gamma": round(float(gamma), 3)},
           "stormevents_TC_auc_H": round(auc(Hd.ravel(), yTC), 3), "ufifas_concord_H": concord(rr.h.values, rr.ratio.values), "ufifas_by_event_H": {ev: round(float(spearmanr(g_.h, g_.ratio)[0]), 2) for ev, g_ in rr.groupby("event")}, "nass_citrus_S": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3)}
    if cfg["rain"] != "none":
        rng = np.random.default_rng(0); null = []
        for i in range(60):
            pa = p.copy(); pa["r"] = pa.groupby("county_code").r.transform(lambda s: rng.permutation(s.values)); pa["r_t"] = (np.log1p(pa.r) - np.log1p(p.r).mean()) / np.log1p(p.r).std(); xp = fit(pa, cfg, x0=xf); null.append(unpack(xp, cfg)[2] if cfg["rain"] == "mult" else unpack(xp, cfg)[5])
        obs = a if cfg["rain"] == "mult" else c; res["rain_perm"] = {"obs": round(float(obs), 3), "null_p95": round(float(np.quantile(null, 0.95)), 3), "p": float((np.array(null) >= obs).mean())}
    out[name] = res; print(name, json.dumps(res))
json.dump(out, open(HERE / "fit_H_results.json", "w"), indent=1, default=float); print("DONE")
