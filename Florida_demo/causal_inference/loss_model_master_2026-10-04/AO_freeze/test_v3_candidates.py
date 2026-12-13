import json, glob, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
# ---- cell-level design temperature and ag-weighted exposure
W = np.load(HERE / "era5_county_weights.npz"); Wm = W["W"]; codes = [str(c) for c in W["county_codes"]]
tm = []; dates = []
for f in sorted(glob.glob(str(HERE / "era5_t2m/*_nightly.npz"))):
    z = np.load(f); tm.append(z["tmin"]); dates.append(z["dates"])
T = np.concatenate(tm); dates = pd.to_datetime(np.concatenate(dates)); ok = np.isfinite(T[:, 0, 0]); T, dates = T[ok], dates[ok]
win = dates.month.isin([11, 12, 1, 2, 3]) & (dates.year >= 2004) & (dates.year <= 2024); Tdes_cell = np.nanquantile(T[win], 0.05, axis=0)   # cell-level p05
dep_cell = np.maximum(Tdes_cell[None] - T, 0)                                                                                        # night x cell
rows = []
for ci, cc in enumerate(codes):
    w = Wm[ci]; m = w > 0; ww = w[m] / w[m].sum()
    rows.append(pd.DataFrame({"date": dates, "county_code": cc, "F_cold": np.nanmax(np.where(m[None], dep_cell, 0).reshape(len(dates), -1), axis=1), "F_agmean": (dep_cell[:, m] * ww[None]).sum(axis=1), "frac_exposed": ((dep_cell[:, m] > 0) * ww[None]).sum(axis=1)}))
n = pd.concat(rows, ignore_index=True)
clim = pd.read_csv(HERE / "county_design_temperature.csv", dtype={"county_code": str}).set_index("county_code").p05
nc = pd.read_csv(HERE / "county_nightly_freeze_2004_2025.csv.gz", dtype={"county_code": str}, usecols=["date", "county_code", "tmin_cold"]); nc["date"] = pd.to_datetime(nc.date); nc["F"] = np.maximum(nc.county_code.map(clim) - nc.tmin_cold, 0)
n = n.merge(nc[["date", "county_code", "F"]], on=["date", "county_code"], how="left"); n["loss_ym"] = n.date.dt.strftime("%Y-%m")
mon = n.groupby(["county_code", "loss_ym"]).agg(F_max=("F", "max"), F2_sum=("F", lambda x: float((x ** 2).sum())), Fag_max=("F_agmean", "max"), Fag2_sum=("F_agmean", lambda x: float((x ** 2).sum())), frac_max=("frac_exposed", "max"), Fcold_cell_max=("F_cold", "max")).reset_index()
print("corr month-level: F_max~F2_sum %.2f, F_max~Fag_max %.2f, F_max~frac_max %.2f" % (spearmanr(mon.F_max, mon.F2_sum)[0], spearmanr(mon.F_max, mon.Fag_max)[0], spearmanr(mon.F_max, mon.frac_max)[0]))
cg = pd.read_csv(HERE / "rma_freeze_county_group_month.csv.gz", dtype={"county_code": str}); cg["county_code"] = cg.county_code.str.zfill(3); cg = cg.merge(mon, on=["county_code", "loss_ym"], how="left").fillna(0)
ph = pd.read_csv(M / "C_censored_rma/pilot_v4/phenology_weights.csv"); phm = {(r.group, int(r.month)): float(r.p) for r in ph.itertuples()}
w = cg[cg.month.isin([11, 12, 1, 2, 3])].copy(); w["phi"] = [max(phm.get((g, int(m)), 1.0), 0.02) for g, m in zip(w.group, w.month)]; w["g"] = w.group.map({g: i for i, g in enumerate(GROUPS)}); w["wt"] = w.liability / w.liability.mean(); w = w.reset_index(drop=True)
CANDS = {"A_Fmax_sq (current)": lambda d: d.F_max.values ** 2, "B_sum_F2 (multi-night)": lambda d: d.F2_sum.values, "C_Fag_max_sq (ag-weighted)": lambda d: d.Fag_max.values ** 2, "D_sum_Fag2": lambda d: d.Fag2_sum.values, "E_Fmax_sq_x_frac": lambda d: d.F_max.values ** 2 * d.frac_max.values, "F_Fcellcold_sq": lambda d: d.Fcold_cell_max.values ** 2}
def S_of(x, df, X): th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * X)
def loss(x, df, X): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, X)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
out = {}
for name, fn in CANDS.items():
    X = fn(w); X = X / np.quantile(X[X > 0], 0.95) if (X > 0).sum() else X; ex = X > 0; pred = np.full(len(w), np.nan)
    for yr in sorted(w.year.unique()):
        tr, te = (w.year != yr).values, (w.year == yr).values; x = minimize(loss, np.r_[np.full(8, np.log(0.1)), np.log(1.0)], args=(w[tr], X[tr]), method="L-BFGS-B").x; pred[te] = S_of(x, w[te], X[te])
    r = {"n_exposed": int(ex.sum()), "spearman_exposed": round(float(spearmanr(pred[ex], w.d_f[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d_f[ex] * w.liability[ex]).sum()), 3)}
    for g in ("citrus", "vegetable", "other_fruit"):
        m = ex & (w.group == g).values; r[g] = (round(float(spearmanr(pred[m], w.d_f[m])[0]), 3), round(float((pred[m] * w.liability[m]).sum() / max((w.d_f[m] * w.liability[m]).sum(), 1)), 2))
    out[name] = r; print(name, r)
json.dump(out, open(HERE / "test_v3_candidates.json", "w"), indent=1, default=float); print("DONE")
