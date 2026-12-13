"""Pre-declared follow-up (event-level check showed a 4-10x model dynamic range vs 22,000x reported): fit S_g = 1-exp(-theta_g phi^gamma F^rho) with rho free (and a logistic-threshold variant) on RMA winter rows (LOYO), then re-run the 15-event magnitude table. Selection by event-level Spearman and big/small ratio, not by RMA fit."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
src = open(HERE / "fit_freeze_layer.py").read(); exec(src.split("def eta(")[0])   # builds w (winter panel with F, phi, g, wt, d_f, pos)
def unpack(x): return np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]), x[10]
def resp(F, rho, f0, kind): return F ** rho if kind == "power" else (F ** 2) / (1 + np.exp(-(F - f0)))   # logistic gate on a quadratic
def S_of(x, df, kind): th, gamma, rho, f0 = unpack(x); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * resp(df.F.values, rho, f0, kind))
def loss(x, df, kind): return float(np.sum(df.wt.values * (df.d_f.values - S_of(x, df, kind)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, kind): return minimize(loss, np.r_[np.full(8, np.log(0.02)), np.log(0.5), np.log(1.5), 4.0], args=(df, kind), method="L-BFGS-B").x
ex = (w.F > 0).values; out = {}
E = pd.read_csv(HERE / "event_level_magnitude_check.csv"); wins = {"SE 2010-01-09": ("2010-01-08", "2010-01-16"), "SE 2010-01-10": ("2010-01-09", "2010-01-16"), "SE 2009-01-21": ("2009-01-20", "2009-01-24"), "SE 2007-02-17": ("2007-02-16", "2007-02-20"), "SE 2010-12-14": ("2010-12-13", "2010-12-18"), "SE 2010-12-27": ("2010-12-26", "2010-12-31"), "SE 2008-01-02": ("2008-01-01", "2008-01-05"), "SE 2010-01-02": ("2010-01-01", "2010-01-06"), "SE 2010-02-26": ("2010-02-25", "2010-02-28"), "SE 2013-03-04": ("2013-03-03", "2013-03-06"), "SE 2012-01-03": ("2012-01-02", "2012-01-06"), "SE 2008-01-03": ("2008-01-02", "2008-01-06"), "FDACS Dec-2010 statewide": ("2010-12-05", "2010-12-30"), "FDACS 2026 Ezra+Gianna (current-season crops excl. nursery)": ("2025-12-28", "2026-02-06")}
z = np.load(HERE / "daily_freeze_2004_2026.npz", allow_pickle=True); dn = pd.to_datetime(z["dates"]); cs = list(z["counties"]); Fd = z["F"]
vg = pd.read_csv(M / "P_county_value_noncitrus/county_group_value_2022.csv", dtype={"county_code": str}).set_index("county_code"); phd = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv")
V = np.array([[vg.loc[c, g] if (c in vg.index and g in vg.columns and vg.loc[c, g] == vg.loc[c, g]) else 0.0 for g in GROUPS] for c in cs])
def event_losses(x, kind):
    th, gamma, rho, f0 = unpack(x); res = []
    for e in E.event:
        d0, d1 = wins[e]; m = (dn >= d0) & (dn <= d1); Fw = Fd[m]; t = Fw.argmax(axis=0); Fpk = Fw.max(axis=0); doy = np.minimum(dn[m][t].dayofyear.values, 365)
        phi = np.stack([phd[g].values[doy - 1] for g in GROUPS], axis=1).clip(0.02, 1); Spk = 1 - np.exp(-th[None, :] * phi ** gamma * resp(Fpk, rho, f0, kind)[:, None]); res.append(float((Spk / 1.65 * V).sum()) / 1e6)
    return np.array(res)
for kind in ("power", "logistic"):
    pred = np.full(len(w), np.nan)
    for yr in sorted(w.year.unique()):
        tr, te = (w.year != yr).values, (w.year == yr).values; pred[te] = S_of(fit(w[tr], kind), w[te], kind)
    xf = fit(w, kind); th, gamma, rho, f0 = unpack(xf); ev = event_losses(xf, kind); big = E.reported_M >= 100
    out[kind] = {"rma_loyo": {"spearman_exposed": round(float(spearmanr(pred[ex], w.d_f[ex])[0]), 3), "ratio_exposed": round(float((pred[ex] * w.liability[ex]).sum() / (w.d_f[ex] * w.liability[ex]).sum()), 3), "citrus": round(float(spearmanr(pred[ex & (w.group == "citrus").values], w.d_f[ex & (w.group == "citrus").values])[0]), 3), "vegetable": round(float(spearmanr(pred[ex & (w.group == "vegetable").values], w.d_f[ex & (w.group == "vegetable").values])[0]), 3)},
                 "params": {"rho": round(float(rho), 2), "f0": round(float(f0), 2), "gamma": round(float(gamma), 2), "theta": {g: round(float(th[i]), 5) for i, g in enumerate(GROUPS)}},
                 "events": {"spearman": round(float(spearmanr(ev, E.reported_M)[0]), 2), "dynamic_range": round(float(ev.max() / max(ev.min(), 1e-3))), "median_ratio_big": round(float(np.median(ev[big] / E.reported_M[big])), 2), "median_ratio_small": round(float(np.median(ev[~big] / E.reported_M[~big])), 2), "model_M": [round(float(v), 1) for v in ev]}}
    print(kind, json.dumps(out[kind]))
print("reference (current, rho=1): events Spearman 0.73, dynamic range 4x, big 0.72, small 16.5; RMA citrus 0.44 veg 0.29")
json.dump(out, open(HERE / "fit_convex_F.json", "w"), indent=1, default=float); print("DONE")
