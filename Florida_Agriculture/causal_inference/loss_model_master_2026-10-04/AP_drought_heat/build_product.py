"""Drought product (v1, spei120 season phi-weighted): daily county x group running season-to-date S, weather-only D (spei120 >= 0), claim layer at season level, gate on D by USDM D2+ and RMA claim rate."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
HERE = Path(__file__).resolve().parent; M = HERE.parent; FORM = "spei120"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(HERE / f"fit_D_season_{FORM}.json")); th = np.array([P["params"]["theta"][g] for g in GROUPS]); rho = P["params"]["rho"]
d = pd.read_csv(HERE / "county_daily_features.csv.gz", dtype={"county_code": str}, usecols=["county_code", "date", FORM, "zheat120", "P", "PET", "Tmax_p90"]); d["date"] = pd.to_datetime(d.date); d = d[(d.date >= "2004-01-01")].sort_values(["county_code", "date"]).reset_index(drop=True)
cs = sorted(d.county_code.unique()); dn = pd.DatetimeIndex(sorted(d.date.unique())); T, C = len(dn), len(cs); cidx = {c: i for i, c in enumerate(cs)}; didx = {t: i for i, t in enumerate(dn)}
Dg = np.full((T, C), np.nan, "float32"); Dg[d.date.map(didx).values, d.county_code.map(cidx).values] = np.maximum(d[FORM].fillna(0), 0).values
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = np.minimum(dn.dayofyear.values, 365); inseason = dn.month.isin([4, 5, 6, 7, 8, 9])
S = np.zeros((T, C, len(GROUPS)), "float32"); yrs = dn.year.values
for gi, g in enumerate(GROUPS):
    phi = ph[g].values[doy - 1].clip(0.02, 1); Dp = Dg * phi[:, None] * inseason[:, None]
    for y in np.unique(yrs):
        m = (yrs == y) & inseason; idx = np.where(m)[0]
        if len(idx) == 0: continue
        run = np.cumsum(np.nan_to_num(Dp[idx]), axis=0) / np.arange(1, len(idx) + 1)[:, None]   # season-to-date phi-weighted mean deficit
        S[idx, :, gi] = 1 - np.exp(-th[gi] * run ** rho)
        off = np.where((yrs == y) & ~inseason & (dn.month > 9))[0]
        if len(off): S[off, :, gi] = S[idx[-1], :, gi]   # hold season value through Oct-Dec (harvest booking)
np.savez_compressed(HERE / "daily_drought_2004_2026.npz", dates=dn.strftime("%Y-%m-%d").values, counties=np.array(cs), groups=np.array(GROUPS), D=Dg, S=S, formula=f"D = max(SPEI-120 deficit z, 0) [gridMET P-PET, county ag-weighted]; S_g = 1-exp(-theta_g * (season-to-date mean of phi_g*D)^{rho})")
# ---- claim layer at season level
w = pd.read_csv(HERE / f"panel_season_{FORM}.csv.gz", dtype={"county_code": str}); w["eta"] = th[w.g.values] * w.D_phimean.values ** rho
def nll(x, df): k = np.exp(x[df.g.values]); b = 1 / (1 + np.exp(-x[8 + df.g.values])); Pq = np.clip(1 - (1 - b) * np.exp(-k * df.eta.values), 1e-6, 1 - 1e-6); y = df.pos.values.astype(float); return -float(np.sum(y * np.log(Pq) + (1 - y) * np.log(1 - Pq)))
xc = minimize(nll, np.r_[np.zeros(8), np.full(8, -1.0)], args=(w,), method="L-BFGS-B").x; k = np.exp(xc[:8]); b = 1 / (1 + np.exp(-xc[8:]))
pred = np.full(len(w), np.nan)
for yr in sorted(w.year.unique()):
    tr, te = (w.year != yr).values, (w.year == yr).values; x_ = minimize(nll, np.r_[np.zeros(8), np.full(8, -1.0)], args=(w[tr],), method="L-BFGS-B").x; pred[te] = 1 - (1 - 1 / (1 + np.exp(-x_[8 + w[te].g.values]))) * np.exp(-np.exp(x_[w[te].g.values]) * w[te].eta.values)
ex = (w.D_phimean > 0).values; y = w.pos.values.astype(float); cal = pd.DataFrame({"pred": pred[ex], "obs": y[ex], "dec": pd.qcut(pred[ex], 6, duplicates="drop")}).groupby("dec", observed=True).agg(n=("obs", "size"), pred=("pred", "mean"), obs=("obs", "mean")).round(3)
claim = {"kappa_claim": {g: round(float(k[i]), 3) for i, g in enumerate(GROUPS)}, "baseline_claim_prob": {g: round(float(b[i]), 3) for i, g in enumerate(GROUPS)}, "loyo_brier": round(float(np.mean((pred[ex] - y[ex]) ** 2)), 4), "brier_climatology": round(float(np.mean((y[ex].mean() - y[ex]) ** 2)), 4), "calibration": cal.reset_index().assign(dec=lambda d: d.dec.astype(str)).to_dict("records")}
print("claim layer season: Brier", claim["loyo_brier"], "vs", claim["brier_climatology"]); print(cal.to_string())
# ---- gate on D (weekly-ish): USDM D2+ rate and RMA season claim rate by D bins
u = pd.read_csv(HERE / "usdm/usdm_fl_county_weekly_2000_2026.csv.gz"); u["county_code"] = u.FIPS.astype(str).str[2:].str.zfill(3); u["date"] = pd.to_datetime(u.MapDate.astype(str)); u["d2"] = u.D2 >= 50; u["d1"] = u.D1 >= 50
dd = pd.DataFrame({"date": np.repeat(dn, C), "county_code": np.tile(cs, T), "D": Dg.ravel()}); m = u.merge(dd, on=["county_code", "date"], how="inner"); bins = [-1e-9, 0.25, 0.5, 1.0, 1.5, 2.0, 10]; m["bin"] = pd.cut(m.D, bins)
gate = m.groupby("bin", observed=True).agg(n=("d2", "size"), p_D1plus=("d1", "mean"), p_D2plus=("d2", "mean")).round(3); print("gate (USDM):"); print(gate.to_string())
P["claim_layer"] = claim; P["gate"] = {"index": "D = max(SPEI-120 deficit z, 0), county ag-weighted, daily", "thresholds_D": {"elevated": 0.5, "likely": 1.0, "severe": 1.5}, "usdm_table": gate.reset_index().assign(bin=lambda d: d.bin.astype(str)).to_dict("records"), "note": "thresholds pre-set at z = 0.5/1.0/1.5 (moderate/severe/extreme in SPEI convention); USDM D2+ shares per bin shown"}
json.dump(P, open(HERE / f"fit_D_season_{FORM}.json", "w"), indent=1, default=float); print("product built", S.shape, "| S>0.05 share peanut %.3f" % float((S[..., 4] > 0.05).mean()))
