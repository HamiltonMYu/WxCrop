"""Fourth question, products of the inputs as additive terms on the current index (post hoc, 2026-11-06), redoing on the
deployed index what U_zero_inflated/ablate_interactions.py did on the earlier U1 model. Core index H = ((w-w0)+/15)^2 e^{a r~}
(rain multiplier, pressure law, w0 free) plus one additive product term c P, P = prod_{i in S} (z_i)+ over a set S of two, three
or four of {wind, rain, ponding, wet hours}, z_i the standardised log1p of the county-month value (daily values standardised with
the same mean and sd for the event scores), P divided by its sd over rows with P > 0. Fitted jointly with w0, a, theta_g, gamma;
scored as fit_H_remaining.py (RMA leave-one-year-out storm-month Spearman and ratio, Storm Events TC AUC, UF/IFAS concordance);
60 within-county permutations of P for c. Baseline: the same code with c fixed at 0 (rain multiplier only). Writes fit_H_product_terms.json."""
import json, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
HERE = Path(__file__).resolve().parent
src = open(HERE / "fit_H.py").read()
head = src.split("out = {}\nfor name, cfg in CANDS.items():")[0]
ns = {"__name__": "__main__", "__file__": str(HERE / "fit_H.py")}; exec(compile(head, str(HERE / "fit_H.py"), "exec"), ns); globals().update(ns)
M = HERE.parent; IP = M / "_inputs"
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "h_max", "d_hours"])
u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u = u.drop_duplicates(["county_code", "group", "loss_ym"])
p = p.merge(u, on=["county_code", "group", "loss_ym"], how="left"); p["hm"] = p.h_max.fillna(0); p["dh"] = p.d_hours.fillna(0)
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dz = pd.to_datetime(z["dates"]); keep = (dz >= "2004-01-01") & (dz <= "2024-12-31"); V = z["values"][keep].astype(float); names = list(z["names"])
h_day = np.nan_to_num(V[..., names.index("h")]); d_day = np.nan_to_num(V[..., names.index("d")]); assert h_day.shape == w_day.shape
# standardised log1p of each input, panel and daily, same mean/sd
Q = {"wind": (p.w.values, w_day), "rain": (p.r.values, rain_day), "ponding": (p.hm.values, h_day), "wet_hours": (p.dh.values, d_day)}
Z, Zd = {}, {}
for k, (col, day) in Q.items():
    l = np.log1p(col); mu, sd = l.mean(), l.std(); Z[k] = np.maximum((l - mu) / sd, 0); Zd[k] = np.maximum((np.log1p(day) - mu) / sd, 0)
def product(S):
    P = np.ones(len(p)); Pd = np.ones_like(w_day)
    for k in S: P = P * Z[k]; Pd = Pd * Zd[k]
    s = P[P > 0].std() if (P > 0).any() else 1.0; return P / s, Pd / s
# model: x = [log th (8), log gamma, a, w0 logit on (0,25), c]
def unpackx(x): return np.exp(x[:8]), np.exp(x[8]), x[9], 25 / (1 + np.exp(-x[10])), x[11]
def Hc(x, w, r_t, P, cfix):
    th, gamma, a, w0, c = unpackx(x); c = 0.0 if cfix else c
    return (np.maximum(w - w0, 0) / 15) ** 2 * np.exp(a * r_t) + c * P
def S_of2(x, df, cfix): th, gamma, a, w0, c = unpackx(x); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * Hc(x, df.w.values, df.r_t.values, df.P.values, cfix))
def loss2(x, df, cfix): return float(np.sum(df.wt.values * (df.d_w.values - S_of2(x, df, cfix)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
X0 = np.r_[np.full(8, np.log(0.15)), np.log(0.45), 0.2, -1.0, 0.0]
def fit2(df, cfix, x0=None): return minimize(loss2, X0 if x0 is None else x0, args=(df, cfix), method="L-BFGS-B", options={"maxiter": 800}).x
def run(name, S, cfix=False, nperm=60):
    q = p.copy(); P, Pd = product(S) if S else (np.zeros(len(p)), np.zeros_like(w_day)); q["P"] = P
    pred = np.full(len(q), np.nan)
    for yr in sorted(q.year.unique()):
        tr, te = q.year != yr, q.year == yr; x = fit2(q[tr], cfix); pred[te.values] = S_of2(x, q[te], cfix)
    xf = fit2(q, cfix); th, gamma, a, w0, c = unpackx(xf); c = 0.0 if cfix else c
    Hd = Hc(xf, w_day, r_t_day, Pd, cfix)
    rep["h"] = [wmax(Hd, c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["h", "ratio"])
    res = {"term": name, "inputs": list(S), "rma_loyo": metrics(q, pred), "params": {"w0": round(float(w0), 2), "a": round(float(a), 3), "c": round(float(c), 4), "gamma": round(float(gamma), 3)},
           "stormevents_TC_auc_H": round(auc(Hd.ravel(), yTC), 3), "ufifas_concord_H": concord(rr.h.values, rr.ratio.values), "share_rows_P_positive": round(float((P > 0).mean()), 3)}
    if not cfix and nperm:
        rng = np.random.default_rng(0); null = []
        for i in range(nperm):
            pa = q.copy(); pa["P"] = pa.groupby("county_code").P.transform(lambda s: rng.permutation(s.values)); null.append(unpackx(fit2(pa, False, x0=xf))[4])
        null = np.abs(np.array(null)); res["c_perm"] = {"obs_abs": round(abs(float(c)), 4), "null_p95_abs": round(float(np.quantile(null, 0.95)), 4), "p": float((null >= abs(c)).mean())}
    print(name, json.dumps(res), flush=True); return res
out = {"baseline_rain_multiplier": run("baseline", (), cfix=True)}
keys = ["wind", "rain", "ponding", "wet_hours"]
for k in (2, 3, 4):
    for S in itertools.combinations(keys, k): out["x".join(S)] = run("x".join(S), S)
json.dump(out, open(HERE / "fit_H_product_terms.json", "w"), indent=1, default=float); print("DONE")
