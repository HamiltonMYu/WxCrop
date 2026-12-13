"""The two remaining pairs (rain + wet hours, ponding + wet hours) for the table in fit_H_all_multipliers.py; same code. """
"""Second question, the 'all in' shape: pressure law (rho=2, w0 free on (0,25)) with rain, ponding and 7-day wet hours together as multipliers,
H = ((w-w0)+/15)^2 exp(a_r r~ + a_h h~ + a_d d~), all three coefficients fitted with the loss model on the RMA panel, leave-one-year-out, and scored as in
fit_H.py (Storm Events TC AUC, UF/IFAS concordance, NASS citrus). Also rain+ponding. Writes fit_H_pair_multipliers.json. Run with the NASA-Graph-Agent venv."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
HERE = Path(__file__).resolve().parent
src = open(HERE / "fit_H.py").read(); head = src.split("out = {}\nfor name, cfg in CANDS.items():")[0]
ns = {"__name__": "__main__", "__file__": str(HERE / "fit_H.py")}; exec(compile(head, str(HERE / "fit_H.py"), "exec"), ns); globals().update(ns)
M = HERE.parent; IP = M / "_inputs"
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "h_max", "d_hours"])
u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u = u.drop_duplicates(["county_code", "group", "loss_ym"])
p = p.merge(u, on=["county_code", "group", "loss_ym"], how="left")
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); keep = (dz >= "2004-01-01") & (dz <= "2024-12-31"); V = z["values"][keep].astype(float); names = list(z["names"])
h_day = np.nan_to_num(V[..., names.index("h")]); d_day = np.nan_to_num(V[..., names.index("d")])
def zcol(col, day):
    lm = np.log1p(col); mu, sd = lm.mean(), lm.std(); return (lm - mu) / sd, (np.log1p(day) - mu) / sd
p["h_t"], h_t_day = zcol(p.h_max.fillna(0).values, h_day); p["d_t"], d_t_day = zcol(p.d_hours.fillna(0).values, d_day)
def Hm(x, cols, w, mats):
    w0 = 25 / (1 + np.exp(-x[9])); R = (np.maximum(w - w0, 0) / 15) ** 2; e = sum(x[10 + i] * m for i, m in enumerate(mats)); return R * np.exp(e)
def S_m(x, cols, df): th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * Hm(x, cols, df.w.values, [df[c].values for c in cols]))
def loss_m(x, cols, df): return float(np.sum(df.wt.values * (df.d_w.values - S_m(x, cols, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit_m(df, cols): x0 = np.r_[np.full(8, np.log(0.15)), np.log(0.45), 0.0, np.full(len(cols), 0.1)]; return minimize(loss_m, x0, args=(cols, df), method="L-BFGS-B", options={"maxiter": 800}).x
DAY = {"r_t": r_t_day, "h_t": h_t_day, "d_t": d_t_day}
out = {}
for cols in (["r_t", "d_t"], ["h_t", "d_t"]):
    pred = np.full(len(p), np.nan)
    for yr in sorted(p.year.unique()):
        tr, te = p.year != yr, p.year == yr; x = fit_m(p[tr], cols); pred[te.values] = S_m(x, cols, p[te])
    xf = fit_m(p, cols); th, gamma = np.exp(xf[:8]), np.exp(xf[8]); w0 = 25 / (1 + np.exp(-xf[9]))
    Hd = Hm(xf, cols, w_day, [DAY[c] for c in cols])
    rep["h"] = [wmax(Hd, c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["h", "ratio"])
    Sc = 1 - np.exp(-th[0] * ph["citrus"].values[doy - 1][:, None].clip(0.02, 1) ** gamma * Hd); Gc["s"] = [wmax(Sc, c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    res = {"multipliers": cols, "rma_loyo": metrics(p, pred), "params": {"w0": round(float(w0), 2), "gamma": round(float(gamma), 3), "coef": {c: round(float(xf[10 + i]), 3) for i, c in enumerate(cols)}},
           "stormevents_TC_auc_H": round(auc(Hd.ravel(), yTC), 3), "ufifas_concord_H": concord(rr.h.values, rr.ratio.values), "ufifas_by_event_H": {ev: round(float(spearmanr(g_.h, g_.ratio)[0]), 2) for ev, g_ in rr.groupby("event")}, "nass_citrus_S": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3)}
    out["+".join(cols)] = res; print("+".join(cols), json.dumps(res), flush=True)
json.dump(out, open(HERE / "fit_H_pair_multipliers.json", "w"), indent=1, default=float); print("DONE")
