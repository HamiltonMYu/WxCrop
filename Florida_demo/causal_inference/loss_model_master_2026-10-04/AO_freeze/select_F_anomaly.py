"""Finalize F: county-relative cold anomaly forms. T_ref(county) = quantile of winter-night coldest-cell Tmin 2004-2024 (p02 / p05), optionally capped at 0 C.
Candidates: depth below T_ref; degree-hours below T_ref (from hourly: approximated by degree-hours below 0 shifted — exact hourly needs cell series, so use nightly: depth x hours_le(T_ref) approx with hours0 scaled); evaluated by StormEvents freeze AUC (crop-free), per-group LOYO (citrus/veg), and claim calibration monotonicity within citrus."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AA = M / "AA_noaa_stormevents"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
n = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}); n["date"] = pd.to_datetime(n.date); n = n[n.date <= "2024-12-31"].copy(); n["loss_ym"] = n.date.dt.strftime("%Y-%m")
win = n[n.date.dt.month.isin([11, 12, 1, 2, 3])]
clim = win.groupby("county_code").tmin_cold.agg(p02=lambda x: x.quantile(0.02), p05=lambda x: x.quantile(0.05), p01=lambda x: x.quantile(0.01)).reset_index(); n = n.merge(clim, on="county_code")
clim.to_csv(HERE / "county_design_temperature.csv", index=False)
C = {}
C["A_depth_p02"] = np.maximum(n.p02 - n.tmin_cold, 0); C["A_depth_p05"] = np.maximum(n.p05 - n.tmin_cold, 0); C["A_depth_p01"] = np.maximum(n.p01 - n.tmin_cold, 0)
C["A_depth_p02_cap0"] = np.maximum(np.minimum(n.p02, 0) - n.tmin_cold, 0)
C["A_depth_p02_x_hours0"] = C["A_depth_p02"] * np.maximum(n.hours0_cold, 1)      # duration proxy
C["A_depth_p02_sq"] = C["A_depth_p02"] ** 2
C["abs_depth0"] = np.maximum(0 - n.tmin_cold, 0)
for k, v in C.items(): n[k] = v.values
# StormEvents
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}; exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA)
yF = nsAA["labels"]["FREEZE"].ravel(); dates = nsAA["dates"]; cs = nsAA["counties"]; didx = {d: i for i, d in enumerate(dates)}; cidx = {c: i for i, c in enumerate(cs)}
def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
ti = n.date.map(didx); ci = n.county_code.map(cidx); ok = (ti.notna() & ci.notna()).values
cg = pd.read_csv(HERE / "rma_freeze_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3)
mon = n.groupby(["county_code", "loss_ym"])[list(C)].max().reset_index(); cg = cg.merge(mon, on=["county_code", "loss_ym"], how="left").fillna({k: 0 for k in C})
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
w = cg[cg.month.isin([11, 12, 1, 2, 3])].copy(); w["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]; w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True)
def S_of(x, df, k): th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * df[k].values)
def loss(x, df, k): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, k)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
out = {}
for k in C:
    A = np.zeros((len(dates), len(cs))); A[ti[ok].astype(int).values, ci[ok].astype(int).values] = n.loc[ok, k].values; Aday = np.maximum(A, np.vstack([A[:1] * 0, A[:-1]]))
    pred = np.full(len(w), np.nan)
    for yr in sorted(w.year.unique()):
        tr, te = (w.year != yr).values, (w.year == yr).values; x = minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(0.5)], args=(w[tr], k), method="L-BFGS-B").x; pred[te] = S_of(x, w[te], k)
    ex = (w[k] > 0).values; r = {"se_auc": round(auc(Aday.ravel(), yF), 3), "n_exposed": int(ex.sum()), "spearman_exposed": round(float(spearmanr(pred[ex], w.d_f[ex])[0]), 3), "ratio_exposed": round(float((pred[ex] * w.liability[ex]).sum() / (w.d_f[ex] * w.liability[ex]).sum()), 3)}
    for g in ("citrus", "vegetable", "other_fruit"):
        m = ex & (w.group == g).values; r[f"{g}"] = (round(float(spearmanr(pred[m], w.d_f[m])[0]), 3), round(float((pred[m] * w.liability[m]).sum() / max((w.d_f[m] * w.liability[m]).sum(), 1)), 2), int(m.sum()))
    # claim calibration within citrus by F quintile among exposed
    cm = w[(w.group == "citrus") & ex].copy(); cm["q"] = pd.qcut(cm[k], 5, duplicates="drop"); r["citrus_claim_by_F_quintile"] = cm.groupby("q", observed=True).pos.mean().round(3).tolist()
    out[k] = r; print(k, r)
json.dump(out, open(HERE / "select_F_anomaly.json", "w"), indent=1, default=float); print("DONE")
