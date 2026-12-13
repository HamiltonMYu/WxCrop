"""Second question with the remaining quantities: the winning shape (pressure law, w0 free on (0,25)) with ponding or 7-day wet hours as the multiplier of wind
in place of rain, fitted and scored exactly as in fit_H.py (RMA leave-one-year-out, Storm Events TC AUC of H, UF/IFAS concordance, NASS citrus, 60 within-county
permutations of the multiplier). Rain is rerun through the same code as the reference. Writes fit_H_remaining.json. Run with the NASA-Graph-Agent venv."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = open(HERE / "fit_H.py").read()
src = src.replace('w0 = cfg["w0"] if cfg["w0"] is not None else 10 + 15 / (1 + np.exp(-x[10]))', 'w0 = cfg["w0"] if cfg["w0"] is not None else cfg.get("w0lo", 10) + (25 - cfg.get("w0lo", 10)) / (1 + np.exp(-x[10]))')
head = src.split("out = {}\nfor name, cfg in CANDS.items():")[0]
ns = {"__name__": "__main__", "__file__": str(HERE / "fit_H.py")}; exec(compile(head, str(HERE / "fit_H.py"), "exec"), ns); globals().update(ns)
M = HERE.parent; IP = M / "_inputs"
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "h_max", "d_hours"])
u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u = u.drop_duplicates(["county_code", "group", "loss_ym"])
p = p.merge(u, on=["county_code", "group", "loss_ym"], how="left"); p["dh"] = p.d_hours.fillna(0); p["hm"] = p.h_max.fillna(0)
print("panel h vs merged h_max max abs diff", float((p.h.fillna(0) - p.hm).abs().max()))
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); keep = (dz >= "2004-01-01") & (dz <= "2024-12-31"); V = z["values"][keep].astype(float); names = list(z["names"])
h_day = np.nan_to_num(V[..., names.index("h")]); d_day = np.nan_to_num(V[..., names.index("d")]); assert h_day.shape == w_day.shape
cfg = dict(rain="mult", rho=2.0, w0=None, w0lo=0.0)
VARS = {"rain": (p.r.values, None), "ponding": (p.hm.values, h_day), "wet_hours": (p.dh.values, d_day)}
out = {}
for name, (mcol, mday) in VARS.items():
    q = p.copy(); lm = np.log1p(mcol); mu, sd = lm.mean(), lm.std(); q["r_t"] = (lm - mu) / sd
    day_t = r_t_day if mday is None else (np.log1p(mday) - mu) / sd
    pred = np.full(len(q), np.nan)
    for yr in sorted(q.year.unique()):
        tr, te = q.year != yr, q.year == yr; x = fit(q[tr], cfg); pred[te.values] = S_of(x, cfg, q[te])
    xf = fit(q, cfg); th, gamma, a, w0, rho, c, r0 = unpack(xf, cfg)
    Hd = Hcore(xf, cfg, w_day, day_t, rain_day, storm_day)
    rep["h"] = [wmax(Hd, c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["h", "ratio"])
    Sc = 1 - np.exp(-th[0] * ph["citrus"].values[doy - 1][:, None].clip(0.02, 1) ** gamma * Hd); Gc["s"] = [wmax(Sc, c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    rng = np.random.default_rng(0); null = []
    for i in range(60):
        pa = q.copy(); pa["r_t"] = pa.groupby("county_code").r_t.transform(lambda s: rng.permutation(s.values)); null.append(unpack(fit(pa, cfg, x0=xf), cfg)[2])
    res = {"multiplier": name, "rma_loyo": metrics(q, pred), "params": {"w0": round(float(w0), 2), "a": round(float(a), 3), "gamma": round(float(gamma), 3)},
           "stormevents_TC_auc_H": round(auc(Hd.ravel(), yTC), 3), "ufifas_concord_H": concord(rr.h.values, rr.ratio.values), "ufifas_by_event_H": {ev: round(float(spearmanr(g_.h, g_.ratio)[0]), 2) for ev, g_ in rr.groupby("event")},
           "nass_citrus_S": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "mult_perm": {"obs": round(float(a), 3), "null_p95": round(float(np.quantile(null, 0.95)), 3), "p": float((np.array(null) >= a).mean())}}
    out[name] = res; print(name, json.dumps(res), flush=True)
json.dump(out, open(HERE / "fit_H_remaining.json", "w"), indent=1, default=float); print("DONE")
