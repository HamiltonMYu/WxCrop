"""Second question under the unified methodology: the shape of the main input alone (no multiplier). Candidates: power 2, 3 or free; threshold w0 fitted on (0,25)
or fixed at tropical-storm force (18 m/s). Fitted and scored as in fit_H.py (RMA leave-one-year-out, Storm Events TC AUC, UF/IFAS concordance, NASS citrus).
Writes fit_H_windonly_shapes.json. Run with the NASA-Graph-Agent venv."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = open(HERE / "fit_H.py").read()
src = src.replace('w0 = cfg["w0"] if cfg["w0"] is not None else 10 + 15 / (1 + np.exp(-x[10]))', 'w0 = cfg["w0"] if cfg["w0"] is not None else cfg.get("w0lo", 10) + (25 - cfg.get("w0lo", 10)) / (1 + np.exp(-x[10]))')
head = src.split("out = {}\nfor name, cfg in CANDS.items():")[0]
ns = {"__name__": "__main__", "__file__": str(HERE / "fit_H.py")}; exec(compile(head, str(HERE / "fit_H.py"), "exec"), ns); globals().update(ns)
CANDS = {"W_p2_w0fit": dict(rain="none", rho=2.0, w0=None, w0lo=0.0), "W_p3_w0fit": dict(rain="none", rho=3.0, w0=None, w0lo=0.0), "W_pfree_w0fit": dict(rain="none", rho=None, w0=None, w0lo=0.0),
         "W_p2_w0_18": dict(rain="none", rho=2.0, w0=18.0), "W_pfree_w0_18": dict(rain="none", rho=None, w0=18.0), "W_p1_w0fit": dict(rain="none", rho=1.0, w0=None, w0lo=0.0)}
out = {}
for name, cfg in CANDS.items():
    q = p.copy(); pred = np.full(len(q), np.nan)
    for yr in sorted(q.year.unique()):
        tr, te = q.year != yr, q.year == yr; x = fit(q[tr], cfg); pred[te.values] = S_of(x, cfg, q[te])
    xf = fit(q, cfg); th, gamma, a, w0, rho, c, r0 = unpack(xf, cfg); Hd = Hcore(xf, cfg, w_day, r_t_day, rain_day, storm_day)
    rep["h"] = [wmax(Hd, c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["h", "ratio"])
    Sc = 1 - np.exp(-th[0] * ph["citrus"].values[doy - 1][:, None].clip(0.02, 1) ** gamma * Hd); Gc["s"] = [wmax(Sc, c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    res = {"rma_loyo": metrics(q, pred), "params": {"w0": round(float(w0), 2), "rho": round(float(rho), 3), "gamma": round(float(gamma), 3)}, "stormevents_TC_auc_H": round(auc(Hd.ravel(), yTC), 3), "ufifas_concord_H": concord(rr.h.values, rr.ratio.values),
           "ufifas_by_event_H": {ev: round(float(spearmanr(g_.h, g_.ratio)[0]), 2) for ev, g_ in rr.groupby("event")}, "nass_citrus_S": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3)}
    out[name] = res; print(name, json.dumps(res), flush=True)
json.dump(out, open(HERE / "fit_H_windonly_shapes.json", "w"), indent=1, default=float); print("DONE")
