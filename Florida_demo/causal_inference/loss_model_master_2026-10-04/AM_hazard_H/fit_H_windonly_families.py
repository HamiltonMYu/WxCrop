"""Second question, across families (post hoc, 2026-11-04): is "wind above a threshold raised to a power" better than
other wind-load families used for vulnerability curves? Wind only, no multiplier. Each family's free parameters are
fitted jointly with theta_g and gamma on the RMA panel (LOYO), then scored crop-free (Storm Events TC AUC, UF/IFAS
concordance) and on the insurance scores, exactly as fit_H_windonly_shapes.py. Writes fit_H_windonly_families.json.
Families (R(w) is zero at w = 0 in all of them):
  power      ((w-w0)+/15)^rho, w0 free in (0,25), rho free                       [reference, = W_pfree_w0fit]
  piecewise  relu(w-18)/15 + s2 relu(w-25)/15 + s3 relu(w-33)/15, s2, s3 free   [U1 form, knots at TS/hurricane/major]
  logistic   sigmoid(k (w-m)) - sigmoid(-k m), m free in (10,50), k free         [S-shaped vulnerability curve]
  expthr     exp(k (w-w0)+) - 1, w0 free in (0,25), k free                       [exponential above a threshold]
Run with the NASA-Graph-Agent venv."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = open(HERE / "fit_H.py").read()
head = src.split("out = {}\nfor name, cfg in CANDS.items():")[0]
ns = {"__name__": "__main__", "__file__": str(HERE / "fit_H.py")}; exec(compile(head, str(HERE / "fit_H.py"), "exec"), ns); globals().update(ns)
sig = lambda z: 1 / (1 + np.exp(-z))
def Rfam(x, cfg, w):
    f = cfg["family"]
    if f == "power":     w0 = 25 * sig(x[10]); rho = np.exp(x[11]); return (np.maximum(w - w0, 0) / 15) ** rho
    if f == "piecewise": s2, s3 = np.exp(x[11]), np.exp(x[12]); return np.maximum(w - 18, 0) / 15 + s2 * np.maximum(w - 25, 0) / 15 + s3 * np.maximum(w - 33, 0) / 15
    if f == "logistic":  m = 10 + 40 * sig(x[10]); k = np.exp(x[11]); return sig(k * (w - m)) - sig(-k * m)
    if f == "expthr":    w0 = 25 * sig(x[10]); k = np.exp(x[11]); return np.exp(k * np.maximum(w - w0, 0)) - 1
    raise ValueError(f)
def params_of(x, cfg):
    f = cfg["family"]
    if f == "power":     return {"w0": round(float(25 * sig(x[10])), 2), "rho": round(float(np.exp(x[11])), 3)}
    if f == "piecewise": return {"s2": round(float(np.exp(x[11])), 3), "s3": round(float(np.exp(x[12])), 3)}
    if f == "logistic":  return {"m": round(float(10 + 40 * sig(x[10])), 2), "k": round(float(np.exp(x[11])), 4)}
    if f == "expthr":    return {"w0": round(float(25 * sig(x[10])), 2), "k": round(float(np.exp(x[11])), 4)}
def Hcore(x, cfg, w, r_t, r, storm): return Rfam(x, cfg, w)
def S_of(x, cfg, df): th, gamma = np.exp(x[:8]), np.exp(x[8]); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * Hcore(x, cfg, df.w.values, df.r_t.values, df.r.values, df.storm.values))
def loss(x, cfg, df): return float(np.sum(df.wt.values * (df.d_w.values - S_of(x, cfg, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
X0S = {"power": np.r_[np.full(8, np.log(0.15)), np.log(0.45), 0.0, -1.0, np.log(2.0), 0.0, 0.0],
       "piecewise": np.r_[np.full(8, np.log(0.15)), np.log(0.45), 0.0, 0.0, 0.0, 0.0, 0.0],
       "logistic": np.r_[np.full(8, np.log(0.5)), np.log(0.45), 0.0, 0.0, np.log(0.3), 0.0, 0.0],
       "expthr": np.r_[np.full(8, np.log(0.15)), np.log(0.45), 0.0, -1.0, np.log(0.1), 0.0, 0.0]}
def fit(df, cfg, x0=None):
    best = None
    for x0_ in ([X0S[cfg["family"]]] if x0 is None else [x0]) + [X0S[cfg["family"]] + np.r_[np.zeros(10), d, 0, 0, 0] for d in (-1.0, 1.0)]:
        r = minimize(loss, x0_, args=(cfg, df), method="L-BFGS-B", options={"maxiter": 800})
        if best is None or r.fun < best.fun: best = r
    return best.x
CANDS = {"power": dict(family="power"), "piecewise_U1": dict(family="piecewise"), "logistic": dict(family="logistic"), "exp_threshold": dict(family="expthr")}
out = {}
for name, cfg in CANDS.items():
    q = p.copy(); pred = np.full(len(q), np.nan)
    for yr in sorted(q.year.unique()):
        tr, te = q.year != yr, q.year == yr; x = fit(q[tr], cfg); pred[te.values] = S_of(x, cfg, q[te])
    xf = fit(q, cfg); th, gamma = np.exp(xf[:8]), np.exp(xf[8]); Hd = Hcore(xf, cfg, w_day, r_t_day, rain_day, storm_day)
    rep["h"] = [wmax(Hd, c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["h", "ratio"])
    Sc = 1 - np.exp(-th[0] * ph["citrus"].values[doy - 1][:, None].clip(0.02, 1) ** gamma * Hd); Gc["s"] = [wmax(Sc, c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    res = {"rma_loyo": metrics(q, pred), "params": {**params_of(xf, cfg), "gamma": round(float(gamma), 3)}, "stormevents_TC_auc_H": round(auc(Hd.ravel(), yTC), 3), "ufifas_concord_H": concord(rr.h.values, rr.ratio.values),
           "ufifas_by_event_H": {ev: round(float(spearmanr(g_.h, g_.ratio)[0]), 2) for ev, g_ in rr.groupby("event")}, "nass_citrus_S": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3),
           "R_at_w": {str(w_): round(float(Rfam(xf, cfg, np.array([w_]))[0]), 3) for w_ in (10, 18, 25, 33, 42, 50)}}
    out[name] = res; print(name, json.dumps(res), flush=True)
json.dump(out, open(HERE / "fit_H_windonly_families.json", "w"), indent=1, default=float); print("DONE")
