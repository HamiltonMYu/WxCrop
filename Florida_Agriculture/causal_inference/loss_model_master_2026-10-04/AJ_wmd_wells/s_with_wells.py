"""Within the 26 well-covered counties: does a measured water-table multiplier exp(b*wt) improve S_storm? Fit b on the monthly RMA panel (LOYO, permutation), then apply to the daily S (eta scaling: S' = 1-(1-S)^(e^{b wt})) and re-run the external checks restricted to covered counties. Variants: all covered counties; excluding Ridge/Tampa (Polk, Highlands, Hillsborough, Pasco)."""
import json, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02")
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(AH / "final_results.json"))["final_params"]; th0 = np.array([P["theta"][g] for g in GROUPS]); gamma0, a0, w0, rho = P["gamma"], P["a_rain"], P["w0_ms"], P["rho"]
cm = pd.read_csv(HERE / "county_month_well_anomaly_combined_v2.csv", dtype={"county_code": str}); cm["county_code"] = cm.county_code.str.zfill(3)
RIDGE = {"105", "055", "057", "101"}
# ---------- monthly panel restricted to covered counties
p = pd.read_csv(AH / "panel_with_S.csv.gz", dtype={"county_code": str}); p["county_code"] = p.county_code.str.zfill(3)
p = p.drop(columns=[c for c in p.columns if c.startswith("S_") or c in ("wt_z", "wt_proxy_z", "h_meas_or_proxy", "h_source", "h_t", "h_proxy_t", "h_nwm_t")]).merge(cm[["county_code", "ym", "wt_z"]].rename(columns={"ym": "loss_ym"}), on=["county_code", "loss_ym"], how="inner")
p["wt"] = (p.wt_z - p.wt_z.mean()) / p.wt_z.std(); print("covered-county panel rows", len(p), "counties", p.county_code.nunique(), "storm rows", int((p.w >= 18).sum()))
def eta(x, df, use_b):
    th = np.exp(x[:8]); gamma, a, b = np.exp(x[8]), x[9], (x[10] if use_b else 0.0); R = (np.maximum(df.w.values - w0, 0) / 15) ** rho
    return th[df.g.values] * df.phi.values ** gamma * R * np.exp(a * df.r_t.values + b * df.wt.values)
def S_of(x, df, use_b): return 1 - np.exp(-eta(x, df, use_b))
def loss(x, df, use_b): return float(np.sum(df.wt_.values * (df.d_w.values - S_of(x, df, use_b)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
p["wt_"] = p.liability / p.liability.mean(); X0 = np.r_[np.log(th0), np.log(gamma0), a0, 0.0]
def fit(df, use_b, x0=None): return minimize(loss, X0 if x0 is None else x0, args=(df, use_b), method="L-BFGS-B", options={"maxiter": 800}).x
def metrics(df, pred):
    st = df.w >= 18; return {"storm_spearman": round(float(spearmanr(pred[st], df.d_w[st])[0]), 3), "storm_pooled_ratio": round(float((pred[st] * df.liability[st]).sum() / (df.d_w[st] * df.liability[st]).sum()), 3)}
def loyo(df, use_b):
    pred = np.full(len(df), np.nan)
    for yr in sorted(df.year.unique()):
        tr, te = df.year != yr, df.year == yr; x = fit(df[tr], use_b); pred[te.values] = S_of(x, df[te], use_b)
    return pred
out = {}
for name, df in {"covered_26": p, "covered_excl_ridge_tampa": p[~p.county_code.isin(RIDGE)]}.items():
    r0 = metrics(df, loyo(df, False)); r1 = metrics(df, loyo(df, True)); xb = fit(df, True); b = float(xb[10])
    rng = np.random.default_rng(0); null = []
    for _ in range(100):
        a_ = df.copy(); a_["wt"] = a_.groupby("county_code").wt.transform(lambda s: rng.permutation(s.values)); null.append(fit(a_, True, x0=xb)[10])
    out[name] = {"n": int(len(df)), "counties": int(df.county_code.nunique()), "loyo_no_wells": r0, "loyo_with_wells": r1, "b": round(b, 3), "perm_b_null_p95": round(float(np.quantile(null, 0.95)), 3), "perm_p": float((np.array(null) >= b).mean())}
    print(name, out[name])
# ---------- daily S with the well multiplier (monthly wt applied to the month's days), external checks on covered counties
zn = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zn["dates"]); cs = list(zn["counties"]); S0 = zn["S"].astype(float); cidx = {c: i for i, c in enumerate(cs)}
ym = dn.strftime("%Y-%m"); wt_map = {(r.county_code, r.ym): r.wt_z for r in cm.itertuples()}; mu, sd = p.wt_z.mean(), p.wt_z.std()
W = np.zeros((len(dn), len(cs)))
for ci, c in enumerate(cs):
    for ti, m_ in enumerate(ym):
        v = wt_map.get((c, m_)); W[ti, ci] = (v - mu) / sd if v is not None else np.nan
covered = {c for c in cs if any((c, m_) in wt_map for m_ in set(ym))}
Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3); Gc = Gc[Gc.county_code.isin(covered)]
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3); rep = rep[rep.county_code.isin(covered)]
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3) if n else None
def wmax(arr, c, d0, d1):
    m = (dn >= d0) & (dn <= d1); return float(arr[m, cidx[c]].max()) if c in cidx and m.any() else np.nan
for name, b, excl in (("no_wells", 0.0, set()), ("wells_b_fit_26", out["covered_26"]["b"], set()), ("wells_b_fit_excl_ridge", out["covered_excl_ridge_tampa"]["b"], RIDGE)):
    mult = np.exp(b * np.nan_to_num(W)); S1 = 1 - (1 - S0) ** mult[..., None]
    g_ = Gc[~Gc.county_code.isin(excl)]; r_ = rep[~rep.county_code.isin(excl)]
    g_ = g_.assign(s=[wmax(S1[..., 0], c, f"{y-1}-06-01", f"{y-1}-11-30") for c, y in zip(g_.county_code, g_.season_end_year)]).dropna(subset=["s"])
    r_ = r_.assign(s=[wmax(S1.max(axis=-1), c, d0, d1) for c, d0, d1 in zip(r_.county_code, r_.window_start, r_.window_end)]).dropna(subset=["s", "ratio"])
    out[name + "_external"] = {"nass_n": int(len(g_)), "nass_spearman": round(float(spearmanr(g_.s, g_.d_prod_obs)[0]), 3), "ufifas_n": int(len(r_)), "ufifas_concord": concord(r_.s.values, r_.ratio.values), "ufifas_by_event": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in r_.groupby("event") if len(s_) >= 8}}
    print(name, out[name + "_external"])
json.dump(out, open(HERE / "s_with_wells.json", "w"), indent=1, default=float); print("DONE")
