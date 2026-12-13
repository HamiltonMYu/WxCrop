"""Choose the freeze hazard form F among pre-declared candidates (policy.json) by crop-free labels, then LOYO crop layer on RMA freeze d."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AA = M / "AA_noaa_stormevents"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
n = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}); n["date"] = pd.to_datetime(n.date); n = n[n.date <= "2024-12-31"]
CANDS = {"F1_depth0_cold": np.maximum(0 - n.tmin_cold, 0), "F1_depth_m2_cold": np.maximum(-2 - n.tmin_cold, 0), "F2_degh0_cold": n.degh0_cold, "F2_degh_m2_cold": n.degh2_cold,
         "F3_depth0_x_hours0_cold": np.maximum(0 - n.tmin_cold, 0) * n.hours0_cold, "F3_depth_m2_x_hours_m2": np.maximum(-2 - n.tmin_cold, 0) * n.hours2_cold,
         "F1_depth0_mean": np.maximum(0 - n.tmin_mean, 0), "F2_degh0_mean": n.degh0_mean, "F2_degh0_cold_sq": n.degh0_cold ** 2 / 10}
for k, v in CANDS.items(): n[k] = v.values
# ---- StormEvents freeze county-day labels (AA machinery; dates 2004-01-01..2024-12-31)
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}; exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA)
yF = nsAA["labels"]["FREEZE"]; dates = nsAA["dates"]; cs = nsAA["counties"]; didx = {d: i for i, d in enumerate(dates)}; cidx = {c: i for i, c in enumerate(cs)}
def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
grid = {}
for k in CANDS:
    A = np.zeros((len(dates), len(cs))); ti = n.date.map(didx); ci = n.county_code.map(cidx); ok = ti.notna() & ci.notna()
    A[ti[ok].astype(int).values, ci[ok].astype(int).values] = n.loc[ok, k].values
    Aday = np.maximum(A, np.vstack([A[:1] * 0, A[:-1]]))  # freeze affecting calendar day d = max(night d-1, night d)
    grid[k] = Aday
# ---- RMA freeze county x group x month
cg = pd.read_csv(HERE / "rma_freeze_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3)
n["loss_ym"] = n.date.dt.strftime("%Y-%m"); mon = n.groupby(["county_code", "loss_ym"])[list(CANDS)].max().reset_index(); cg = cg.merge(mon, on=["county_code", "loss_ym"], how="left").fillna({k: 0 for k in CANDS})
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
cg["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(cg.group, cg.month)]; cg["g"] = cg.group.map({g: i for i, g in enumerate(GROUPS)}); cg["wt"] = cg.liability / cg.liability.mean()
def S_of(x, df, k):
    th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * df[k].values)
def loss(x, df, k): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, k)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
out = {}
for k in CANDS:
    cm = cg.groupby(["county_code", "loss_ym"]).agg(F=(k, "max"), pos=("pos", "max"), I=("I_freeze", "sum")).reset_index(); cm["big"] = cm.I > 1e5
    q = cm[cm.F > 0].F.quantile([0.5, 0.8, 0.95]).values if (cm.F > 0).sum() > 50 else [0, 0, 0]; bins = [-1e-9, 1e-9, q[0], q[1], q[2], 1e9]; cm["bin"] = pd.cut(cm.F, bins)
    cal = cm.groupby("bin", observed=True).agg(n=("pos", "size"), p_claim=("pos", "mean"), p_big=("big", "mean")).round(3)
    sc = k if k in cg.columns else None; pred = np.full(len(cg), np.nan); x0 = np.r_[np.full(8, np.log(0.05)), np.log(0.5)]
    for yr in sorted(cg.year.unique()):
        tr, te = cg.year != yr, cg.year == yr; x = minimize(loss, x0, args=(cg[tr], k), method="L-BFGS-B").x; pred[te.values] = S_of(x, cg[te], k)
    wn = cg.loss_ym.str[5:7].astype(int).isin([11, 12, 1, 2, 3]) & (cg[k] > 0)
    out[k] = {"stormevents_freeze_auc": round(auc(grid[k].ravel(), yF.ravel()), 3), "stormevents_top1pct_precision": round(float(yF.ravel()[np.argpartition(-grid[k].ravel(), int(0.01 * yF.size))[:int(0.01 * yF.size)]].mean()), 3),
              "claim_calibration": cal.reset_index().assign(bin=lambda d: d.bin.astype(str)).to_dict("records"), "rma_loyo_winter_spearman": round(float(spearmanr(pred[wn], cg.d_f[wn])[0]), 3), "rma_loyo_winter_ratio": round(float((pred[wn] * cg.liability[wn]).sum() / max((cg.d_f[wn] * cg.liability[wn]).sum(), 1)), 3), "n_winter_rows": int(wn.sum())}
    print(k, "| SE AUC", out[k]["stormevents_freeze_auc"], "top1%", out[k]["stormevents_top1pct_precision"], "| claim P by bin", [c["p_claim"] for c in out[k]["claim_calibration"]], "| RMA LOYO winter Spearman", out[k]["rma_loyo_winter_spearman"], "ratio", out[k]["rma_loyo_winter_ratio"])
json.dump(out, open(HERE / "select_F_results.json", "w"), indent=1, default=float); print("DONE")
