"""Freeze line v6 (PRISM): F = ag-weighted mean exceedance below cell design temperature (PRISM 4 km), S_g = 1-exp(-theta phi^gamma F^2 exp(c z_TCC)); fit crop layer + claim layer, gate table, daily product 2004-2026."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
w = pd.read_csv(HERE / "panel_prism_winter.csv.gz", dtype={"county_code": str}); w["county_code"] = w.county_code.str.zfill(3); ex = (w.F > 0).values
_ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); _phm = {(r.group, int(r.month)): float(r.p) for r in _ph.itertuples()}   # 2026-10-19 (AU): monthly phi with the establishment-cost floor
w["phi"] = [max(_phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]
mu, sd =float(np.nanmean(w.TCC[ex])), float(np.nanstd(w.TCC[ex]))
def S_of(x, df): th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * df.F.values ** 2 * np.exp(x[9] * df.z_TCC.values))
def loss(x, df): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
xf = minimize(loss, np.r_[np.full(8, np.log(0.004)), np.log(3.0), 0.0], args=(w,), method="L-BFGS-B").x; th, gamma, c = np.exp(xf[:8]), float(np.exp(xf[8])), float(xf[9])
w["eta"] = th[w.g.values] * w.phi.values ** gamma * w.F.values ** 2 * np.exp(c * w.z_TCC.values)
def nll(x, df):
    k = np.exp(x[df.g.values]); b = 1 / (1 + np.exp(-x[8 + df.g.values])); P = np.clip(1 - (1 - b) * np.exp(-k * df.eta.values), 1e-6, 1 - 1e-6); y = df.pos.values.astype(float); return -float(np.sum(y * np.log(P) + (1 - y) * np.log(1 - P)))
xc = minimize(nll, np.r_[np.zeros(8), np.full(8, -2.5)], args=(w,), method="L-BFGS-B").x; k = np.exp(xc[:8]); b = 1 / (1 + np.exp(-xc[8:])); predP = np.full(len(w), np.nan)
for yr in sorted(w.year.unique()):
    tr, te = (w.year != yr).values, (w.year == yr).values; x_ = minimize(nll, np.r_[np.zeros(8), np.full(8, -2.5)], args=(w[tr],), method="L-BFGS-B").x; kk = np.exp(x_[w[te].g.values]); bb = 1 / (1 + np.exp(-x_[8 + w[te].g.values])); predP[te] = 1 - (1 - bb) * np.exp(-kk * w[te].eta.values)
y = w.pos.values.astype(float); brier = float(np.mean((predP[ex] - y[ex]) ** 2)); base = float(np.mean((y[ex].mean() - y[ex]) ** 2))
cm = w.groupby(["county_code", "loss_ym"]).agg(F=("F", "max"), pos=("pos", "max"), I=("I_freeze", "sum")).reset_index(); cm["big"] = cm.I > 1e5
qs = cm[cm.F > 0].F.quantile([0.5, 0.75, 0.9, 0.97]).values; bins = [-1e-9, 1e-9] + list(qs) + [99]; cm["bin"] = pd.cut(cm.F, bins); gate = cm.groupby("bin", observed=True).agg(n=("pos", "size"), p_claim=("pos", "mean"), p_big=("big", "mean")).round(3); gate.reset_index().assign(bin=lambda d: d.bin.astype(str)).to_csv(HERE / "F_calibration_table_v6_prism.csv", index=False)
print("gate table (F_agmean):"); print(gate.to_string())
P = json.load(open(HERE / "fit_freeze_layer.json")); P.setdefault("params_v5_era5", P["params"]); P.setdefault("claim_layer_v5_era5", P["claim_layer"]); P["params_v6_pre_AU"] = P["params"]; P["claim_layer_v6_pre_AU"] = P["claim_layer"]
P["params"] = {"theta": {g: round(float(th[i]), 6) for i, g in enumerate(GROUPS)}, "gamma": round(gamma, 3), "rho": 2.0, "tcc_coef": round(c, 3), "tcc_mean": round(mu, 4), "tcc_sd": round(sd, 4), "F_def": "PRISM 4 km daily tmin: ag-weighted mean over county cells of max(T_design_cell(p05 winter 2004-2024) - Tmin_cell, 0), degC; night label = PRISM day - 1", "form": "v6 PRISM: S_g = 1-exp(-theta_g phi_g^gamma F^2 exp(c_tcc z_TCC))", "source_switch": "ERA5 -> PRISM 2026-10-11 (FAWN diagnostic; StormEvents AUC 0.981 -> 0.991)"}
P["claim_layer"] = {"kappa_claim": {g: round(float(k[i]), 3) for i, g in enumerate(GROUPS)}, "baseline_claim_prob": {g: round(float(b[i]), 3) for i, g in enumerate(GROUPS)}, "loyo_brier_exposed": round(brier, 4), "brier_climatology_exposed": round(base, 4), "form": "v6 PRISM"}
P["gate_v6"] = {"thresholds_F_agmean": {"elevated": float(qs[0]), "likely": float(qs[2]), "severe": float(qs[3])}, "note": "quantiles of exposed county-month F (p50/p90/p97); claim probabilities in F_calibration_table_v6_prism.csv"}
json.dump(P, open(HERE / "fit_freeze_layer.json", "w"), indent=1, default=float); print("params v6: c_tcc %.3f gamma %.2f theta citrus %.5f veg %.5f | claim Brier %.4f vs %.4f | gate thresholds" % (c, gamma, th[0], th[7], brier, base), P["gate_v6"]["thresholds_F_agmean"])
# ---- daily product
n = pd.read_csv(HERE / "county_nightly_freeze_prism_2003_2026.csv.gz", dtype={"county_code": str}); n["date"] = pd.to_datetime(n.date); n["county_code"] = n.county_code.str.zfill(3); n["night"] = n.date - pd.Timedelta(days=1)
tcc = pd.read_csv(HERE / "county_nightly_tcc_2004_2026.csv.gz", dtype={"county_code": str}); tcc["date"] = pd.to_datetime(tcc.date); tcc["county_code"] = tcc.county_code.str.zfill(3); n = n.merge(tcc.rename(columns={"date": "night"}), on=["night", "county_code"], how="left")
clim = pd.read_csv(HERE / "county_design_temperature_prism.csv", dtype={"county_code": str}); clim["county_code"] = clim.county_code.str.zfill(3)
dates = pd.date_range("2004-01-01", "2026-03-31"); cs = sorted(n.county_code.unique()); cidx = {c_: i for i, c_ in enumerate(cs)}; didx = {d: i for i, d in enumerate(dates)}
F = np.zeros((len(dates), len(cs)), "float32"); T = np.full((len(dates), len(cs)), np.nan, "float32"); TC = np.full((len(dates), len(cs)), np.nan, "float32"); MU = np.ones((len(dates), len(cs)), "float32"); FR = np.zeros((len(dates), len(cs)), "float32"); FC = np.zeros((len(dates), len(cs)), "float32")
nn = n[n.night.isin(didx)]; a = nn.night.map(didx).astype(int).values; b_ = nn.county_code.map(cidx).astype(int).values
F[a, b_] = nn.F_ag_mean.fillna(0).values; T[a, b_] = nn.tmin_ag_cold.values; TC[a, b_] = nn.TCC.values; MU[a, b_] = np.exp(c * ((nn.TCC.fillna(mu) - mu) / sd)).values; FR[a, b_] = nn.ag_frac_exposed.fillna(0).values; FC[a, b_] = np.maximum(nn.p05_cold.values - nn.tmin_cold.values, 0) if "p05_cold" in nn.columns else 0
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = dates.dayofyear.values.clip(1, 365)
S = np.stack([1 - np.exp(-th[i] * ph[g].values[doy - 1][:, None].clip(0.02, 1) ** gamma * F ** 2 * MU) for i, g in enumerate(GROUPS)], axis=-1).astype("float32")
np.savez_compressed(HERE / "daily_freeze_2004_2026.npz", dates=dates.strftime("%Y-%m-%d").values, counties=np.array(cs), groups=np.array(GROUPS), F=F, tmin_cold=T, ag_frac_exposed=FR, tcc=TC, tcc_mult=MU, S=S, T_design_p05=np.array([clim.set_index("county_code").p05_ag.get(c_, np.nan) for c_ in cs], "float32"), formula="v6 PRISM: F = ag-weighted mean exceedance below cell design temp; S_g = 1-exp(-theta phi^gamma F^2 exp(c z_TCC))")
print("product v6: F>0 share", round(float((F > 0).mean()), 4), "max F", round(float(F.max()), 2), "max S citrus", round(float(S[..., 0].max()), 3), "| 2010-01-10 Hendry/Polk S veg", round(float(S[didx[pd.Timestamp('2010-01-10')], cidx['051'], 7]), 3), round(float(S[didx[pd.Timestamp('2010-01-10')], cidx['105'], 7]), 3))
