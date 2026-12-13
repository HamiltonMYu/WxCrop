"""Adopt structure C: dose = D_phimean(120 d) + c*F30 (slow + flash deficit), rho free, heat multiplier exp(c2 zH30). Permutation for c2 (within county, 100) and for the flash share c (shuffle F30 within county). Claim layer, daily product, params."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
exec(open(HERE / "test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0]); ex = ((w.D_phimean > 0) | (w.F30 > 0)).values
def S_of(x, df): th, rho, c, c2 = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]), x[10]; return 1 - np.exp(-th[df.g.values] * np.maximum(df.D_phimean.values + c * df.F30.values, 0) ** rho * np.exp(c2 * df.z_H30.values))
def loss(x, df): return float(np.sum(df.wt.values * (df.d.values - S_of(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(df, x0=None): return minimize(loss, np.r_[np.full(8, np.log(0.05)), np.log(0.5), np.log(0.7), 0.1] if x0 is None else x0, args=(df,), method="L-BFGS-B").x
xf = fit(w); th = np.exp(xf[:8]); rho = float(np.exp(xf[8])); c = float(np.exp(xf[9])); c2 = float(xf[10]); rng = np.random.default_rng(2); nullH, nullF = [], []
for _ in range(200):
    a = w.copy(); a["z_H30"] = a.groupby("county_code").z_H30.transform(lambda s: rng.permutation(s.values)); nullH.append(float(fit(a, x0=xf)[10]))
    b = w.copy(); b["F30"] = b.groupby("county_code").F30.transform(lambda s: rng.permutation(s.values)); nullF.append(float(np.exp(fit(b, x0=xf)[9])))
out = {"params": {"rho": rho, "flash_share_c": c, "heat_coef": c2, "theta": {g: float(th[i]) for i, g in enumerate(GROUPS)}, "H30_z_stats": [float(np.nanmean(w[ex].H30)), float(np.nanstd(w[ex].H30))]},
       "perm_heat": {"obs": round(c2, 3), "p95_abs": round(float(np.quantile(np.abs(nullH), 0.95)), 3), "p": float((np.abs(nullH) >= abs(c2)).mean())}, "perm_flash_share": {"obs": round(c, 3), "null_p95": round(float(np.quantile(nullF, 0.95)), 3), "p": float((np.array(nullF) >= c).mean())}}
print("params rho %.3f c %.3f heat %.3f | perm heat" % (rho, c, c2), out["perm_heat"], "| perm flash", out["perm_flash_share"])
json.dump(out, open(HERE / "perm200_finalize_v3.json", "w"), indent=1, default=float); print("DONE")
