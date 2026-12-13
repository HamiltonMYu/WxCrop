"""Start-point audit for the hurricane (AM H4b / S v2.1) and freeze (AO v6) crop-layer fits: 16 random starts each; report loss and key coefficients of all distinct optima."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
M = Path(__file__).resolve().parent.parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
out = {}
# --- hurricane: panel from AH fit_new_S (p: w, r_t, phi, g, d_w, wt); H4b: rho=2, w0 free (0,25), a free
src = open(M / "AH_new_S/fit_new_S.py").read(); ns = {"__file__": str(M / "AH_new_S/fit_new_S.py")}; exec(src.split("# ---------- model")[0], ns); p = ns["p"]
def Sh(x, df): th, gamma, a, w0 = np.exp(x[:8]), np.exp(x[8]), x[9], 25 / (1 + np.exp(-x[10])); return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * (np.maximum(df.w.values - w0, 0) / 15) ** 2 * np.exp(a * df.r_t.values))
def Lh(x): return float(np.sum(p.wt.values * (p.d_w.values - Sh(x, p)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
rng = np.random.default_rng(0); sols = []
for i in range(16):
    x0 = np.r_[rng.uniform(np.log(0.02), np.log(0.5), 8), np.log(rng.uniform(0.2, 1.5)), rng.uniform(-0.3, 0.6), rng.uniform(-3, 2)]; r = minimize(Lh, x0, method="L-BFGS-B", options={"maxiter": 2000}); sols.append((r.fun, r.x))
sols.sort(key=lambda s: s[0]); uniq = []
for f, x in sols:
    if not any(abs(f - u[0]) < 1e-4 for u in uniq): uniq.append((f, x))
out["hurricane_H4b"] = {"n_distinct_optima": len(uniq), "optima": [{"loss": round(f, 5), "gamma": round(float(np.exp(x[8])), 3), "a_rain": round(float(x[9]), 3), "w0": round(float(25 / (1 + np.exp(-x[10]))), 2), "theta_citrus": round(float(np.exp(x[0])), 4), "theta_cotton": round(float(np.exp(x[1])), 4)} for f, x in uniq[:5]], "reported_v21": {"gamma": 0.43, "a_rain": 0.224, "w0": 4.68}}
print("hurricane:", out["hurricane_H4b"])
# --- freeze v6: panel_prism_winter (F, TCC, phi, g, d_f, wt); S = 1-exp(-theta phi^gamma F^2 exp(c zTCC))
w = pd.read_csv(M / "AO_freeze/panel_prism_winter.csv.gz"); ex = (w.F > 0).values; w["z_TCC"] = ((w.TCC - np.nanmean(w.TCC[ex])) / np.nanstd(w.TCC[ex])).fillna(0)
def Sf(x, df): th, gamma, c = np.exp(x[:8]), np.exp(x[8]), x[9]; return 1 - np.exp(-th[df.g.values] * df.phi.values ** gamma * df.F.values ** 2 * np.exp(c * df.z_TCC.values))
def Lf(x): return float(np.sum(w.wt.values * (w.d_f.values - Sf(x, w)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
sols = []
for i in range(16):
    x0 = np.r_[rng.uniform(np.log(0.0005), np.log(0.05), 8), np.log(rng.uniform(0.3, 4.0)), rng.uniform(-0.8, 0.4)]; r = minimize(Lf, x0, method="L-BFGS-B", options={"maxiter": 2000}); sols.append((r.fun, r.x))
sols.sort(key=lambda s: s[0]); uniq = []
for f, x in sols:
    if not any(abs(f - u[0]) < 1e-4 for u in uniq): uniq.append((f, x))
out["freeze_v6"] = {"n_distinct_optima": len(uniq), "optima": [{"loss": round(f, 5), "gamma": round(float(np.exp(x[8])), 3), "c_tcc": round(float(x[9]), 3), "theta_citrus": round(float(np.exp(x[0])), 5), "theta_vegetable": round(float(np.exp(x[7])), 5)} for f, x in uniq[:5]]}
P = json.load(open(M / "AO_freeze/fit_freeze_layer.json")); out["freeze_v6"]["reported"] = {"gamma": P["params"].get("gamma"), "c_tcc": P["params"].get("tcc_coef")}
print("freeze:", out["freeze_v6"]); json.dump(out, open(M / "AP_drought_heat/multistart_audit_H_Fz.json", "w"), indent=1); print("DONE")
