"""Check 2026-12-13: leave-one-year-out ratio of totals for the adopted freeze and dry-heat loss models (the hurricane value is 1.02 in check_loyo_brier.json).
Each year of 2004-2024 is left out in turn, the model is refitted on the other years (same loss, penalty and start values as the adopted fits), and the left-out year is predicted.
Ratio of totals = liability-weighted sum of predicted damage fraction over the sum of recorded damage fraction, on the exposed rows (freeze: F > 0; dry heat: D_phimean > 0 or F30 > 0), the rows on which the Brier scores of Supplementary Table 7 are computed.
Interval: resampling the years 2,000 times. Freeze model: AO_freeze/build_prism_product.py (v6 PRISM, cloud multiplier). Dry-heat model: AP_drought_heat/finalize_v3.py (structure C)."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
def summary(df, pred, ex, label):
    yrs = np.array(sorted(df.year.unique())); L = df.liability.values; d = df.d_obs.values
    num = {y: float((pred[ex & (df.year == y).values] * L[ex & (df.year == y).values]).sum()) for y in yrs}; den = {y: float((d[ex & (df.year == y).values] * L[ex & (df.year == y).values]).sum()) for y in yrs}
    ratio = sum(num.values()) / sum(den.values()); rng = np.random.default_rng(0); bs = []
    for _ in range(2000):
        s = rng.choice(yrs, len(yrs)); a = sum(num[y] for y in s); b = sum(den[y] for y in s); bs.append(a / b if b > 0 else np.nan)
    per = {int(y): (round(num[y] / den[y], 2) if den[y] > 0 else None) for y in yrs}; share = {int(y): round(den[y] / sum(den.values()), 3) for y in yrs}
    return {"rows_exposed": int(ex.sum()), "years": int(len(yrs)), "ratio_of_totals": round(ratio, 3), "ci95_year_resampling": [round(float(np.nanquantile(bs, .025)), 3), round(float(np.nanquantile(bs, .975)), 3)],
            "spearman_exposed": round(float(spearmanr(pred[ex], d[ex])[0]), 3), "by_group_ratio": {g: (round(float((pred[m] * L[m]).sum() / (d[m] * L[m]).sum()), 2) if (d[m] * L[m]).sum() > 1e3 else None) for g in GROUPS for m in [ex & (df.group == g).values] if m.sum() > 0}, "share_of_recorded_loss_by_year": share, "ratio_by_year": per}
out = {}
# ---- freeze (v6 PRISM)
src = open(M / "AO_freeze/build_prism_product.py").read().split("xf = minimize(")[0]; ns = {"__name__": "x", "__file__": str(M / "AO_freeze/build_prism_product.py")}; exec(compile(src, "build_prism_product_head", "exec"), ns)
w = ns["w"]; ex = ns["ex"]; S_of, loss = ns["S_of"], ns["loss"]; x0 = np.r_[np.full(8, np.log(0.004)), np.log(3.0), 0.0]; w["d_obs"] = w.d_f.values
fit = lambda df: minimize(loss, x0, args=(df,), method="L-BFGS-B").x
pred = np.full(len(w), np.nan)
for yr in sorted(w.year.unique()):
    tr, te = (w.year != yr).values, (w.year == yr).values; pred[te] = S_of(fit(w[tr]), w[te])
out["freeze"] = summary(w, pred, ex, "freeze"); print("freeze", out["freeze"]["ratio_of_totals"], out["freeze"]["ci95_year_resampling"], out["freeze"]["spearman_exposed"])
# ---- dry heat (structure C)
dh = HERE.parent / "AP_drought_heat"; ns2 = {"__name__": "x", "__file__": str(dh / "finalize_v3.py"), "HERE": dh, "M": M, "GROUPS": GROUPS}
import os; cwd = os.getcwd(); os.chdir(dh)
exec("import json, numpy as np, pandas as pd\nfrom pathlib import Path\nfrom scipy.optimize import minimize\nfrom scipy.stats import spearmanr\n", ns2)
exec(open(dh / "test_flash.py").read().split("def S_mult(")[0].split("print(\"corr with")[0], ns2); os.chdir(cwd)
w2 = ns2["w"]; ex2 = ((w2.D_phimean > 0) | (w2.F30 > 0)).values; w2["d_obs"] = w2.d.values
def S2(x, df): th, rho, c, c2 = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]), x[10]; return 1 - np.exp(-th[df.g.values] * np.maximum(df.D_phimean.values + c * df.F30.values, 0) ** rho * np.exp(c2 * df.z_H30.values))
def loss2(x, df): return float(np.sum(df.wt.values * (df.d.values - S2(x, df)) ** 2)) + 1e-3 * np.sum(x[:8] ** 2)
x02 = np.r_[np.full(8, np.log(0.05)), np.log(0.5), np.log(0.7), 0.1]; fit2 = lambda df: minimize(loss2, x02, args=(df,), method="L-BFGS-B").x
pred2 = np.full(len(w2), np.nan)
for yr in sorted(w2.year.unique()):
    tr, te = (w2.year != yr).values, (w2.year == yr).values; pred2[te] = S2(fit2(w2[tr]), w2[te])
out["dry_heat"] = summary(w2, pred2, ex2, "dry heat"); print("dry heat", out["dry_heat"]["ratio_of_totals"], out["dry_heat"]["ci95_year_resampling"], out["dry_heat"]["spearman_exposed"])
# in-sample check that the refit reproduces the adopted parameters
xa = fit2(w2); out["dry_heat"]["refit_rho"] = round(float(np.exp(xa[8])), 3); xf = fit(w); out["freeze"]["refit_gamma"] = round(float(np.exp(xf[8])), 3); out["freeze"]["refit_tcc_coef"] = round(float(xf[9]), 3)
json.dump(out, open(HERE / "check_loyo_freeze_dryheat.json", "w"), indent=1); print("saved")
