"""Structure check (declared): v2 fit gave rho=0.07 (base dose nearly flat; modifiers carry the signal). Compare physically distinct doses on the season panel, LOYO:
 A: D_phimean^rho * exp(c1 zF30 + c2 zH30)           [v2]
 B: F30^rho * exp(c2 zH30)                           [flash deficit as the dose, heat multiplier]
 C: (D_phimean + c*F30)^rho * exp(c2 zH30)           [slow + flash additive dose, heat multiplier]
 D: F30^rho (no heat)
Report LOYO, rho, 2023 ratio. Prefer the simplest with rho in a sane range (0.3-1.5) within 0.01 of the best."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
exec(open(HERE / "test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0])
ex = ((w.D_phimean > 0) | (w.F30 > 0)).values
def mk(kind):
    def S(x, df):
        th, rho = np.exp(x[:8]), np.exp(x[8])
        if kind == "A": dose = df.D_phimean.values; mult = np.exp(x[9] * df.z_F30.values + x[10] * df.z_H30.values)
        elif kind == "B": dose = df.F30.values; mult = np.exp(x[9] * df.z_H30.values)
        elif kind == "C": dose = df.D_phimean.values + np.exp(x[9]) * df.F30.values; mult = np.exp(x[10] * df.z_H30.values)
        else: dose = df.F30.values; mult = 1.0
        return 1 - np.exp(-th[df.g.values] * np.maximum(dose, 0) ** rho * mult)
    return S
NX = {"A": 11, "B": 10, "C": 11, "D": 9}
def loss(S, x, df): return float(np.sum(df.wt.values * (df.d.values - S(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
def fit(S, df, n): return minimize(lambda x: loss(S, x, df), np.r_[np.full(8, np.log(0.05)), np.log(0.6), np.zeros(n - 9)], method="L-BFGS-B").x
out = {}
for kind in "ABCD":
    S = mk(kind); pred = np.full(len(w), np.nan)
    for yr in sorted(w.year.unique()):
        tr, te = (w.year != yr).values, (w.year == yr).values; pred[te] = S(fit(S, w[tr], NX[kind]), w[te])
    xf = fit(S, w, NX[kind]); e23 = ex & (w.year == 2023).values
    out[kind] = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d[ex] * w.liability[ex]).sum()), 3), "rho": round(float(np.exp(xf[8])), 3), "extra": [round(float(v), 3) for v in xf[9:]],
                 **{g: round(float(spearmanr(pred[ex & (w.group == g).values], w.d[ex & (w.group == g).values])[0]), 3) for g in ("peanut", "cotton", "grain_oilseed")}, "ratio_2023": round(float((pred[e23] * w.liability[e23]).sum() / (w.d[e23] * w.liability[e23]).sum()), 2)}
    print(kind, out[kind])
json.dump(out, open(HERE / "structure_test.json", "w"), indent=1); print("DONE")
