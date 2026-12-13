import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
exec(open(HERE / "test_practice_modifier.py").read().split("def S_of(")[0].split("print(\"field-crop rows")[0])
def S_of(x, df): th, rho, c, c2, c3 = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]), x[10], x[11]; return 1 - np.exp(-th[df.g.values] * np.maximum(df.D_phimean.values + c * df.F30.values, 0) ** rho * np.exp(c2 * df.z_H30.values + c3 * df.z_irr.values))
def loss(x, df): return float(np.sum(df.wt.values * (df.d.values - S_of(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
rng = np.random.default_rng(0); sols = []
for i in range(24):
    x0 = np.r_[rng.uniform(np.log(0.01), np.log(0.3), 8), np.log(rng.uniform(0.3, 1.2)), np.log(rng.uniform(0.3, 1.5)), rng.uniform(-0.3, 0.4), rng.uniform(-0.5, 0.6)]
    r = minimize(loss, x0, args=(w,), method="L-BFGS-B", options={"maxiter": 2000}); sols.append((r.fun, r.x))
sols.sort(key=lambda s: s[0]); best = sols[0][1]
print("best loss %.5f | rho %.3f flash %.3f heat %.3f nonirr %.3f" % (sols[0][0], np.exp(best[8]), np.exp(best[9]), best[10], best[11]))
print("top-6 solutions (loss, nonirr coef, heat, rho):", [(round(s[0], 5), round(float(s[1][11]), 3), round(float(s[1][10]), 3), round(float(np.exp(s[1][8])), 2)) for s in sols[:6]])
print("loss at nonirr=+0.28 vs -0.08 (others at best):", [round(loss(np.r_[best[:11], v], w), 5) for v in (0.28, -0.08, 0.0)])
# LOYO with multistart inside each fold (3 starts) for the best structure
def fit_ms(df, n=3):
    cands = []
    for i in range(n):
        x0 = np.r_[np.full(8, np.log(0.05)), np.log(0.5), np.log(0.7), 0.1, [0.0, 0.3, -0.1][i]]; r = minimize(loss, x0, args=(df,), method="L-BFGS-B"); cands.append((r.fun, r.x))
    return min(cands, key=lambda s: s[0])[1]
pred = np.full(len(w), np.nan); coefs = []
for yr in sorted(w.year.unique()):
    tr, te = (w.year != yr).values, (w.year == yr).values; xf = fit_ms(w[tr]); pred[te] = S_of(xf, w[te]); coefs.append(float(xf[11]))
print("LOYO (multistart) exposed Spearman %.3f | fold nonirr coefs: min %.2f median %.2f max %.2f" % (spearmanr(pred[ex], w.d[ex])[0], min(coefs), np.median(coefs), max(coefs)))
for g in ("peanut", "cotton", "grain_oilseed"): m = ex & (w.group == g).values; print(f"  {g}: {spearmanr(pred[m], w.d[m])[0]:.3f}")
json.dump({"best": {"loss": sols[0][0], "rho": float(np.exp(best[8])), "flash": float(np.exp(best[9])), "heat": float(best[10]), "nonirr": float(best[11])}, "top6": [(float(s[0]), float(s[1][11])) for s in sols[:6]], "loyo_fold_nonirr_coefs": coefs}, open(HERE / "multistart_v4.json", "w"), indent=1); print("DONE")
