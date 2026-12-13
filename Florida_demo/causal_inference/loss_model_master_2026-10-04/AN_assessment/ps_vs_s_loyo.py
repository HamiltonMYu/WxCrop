"""Post-hoc (2026-11-11). If the final answer is P_g*S_g (the product's original headline) instead of S_g,
which validation conclusions change? Same model, no refit of the form. Leave-one-year-out: for each year,
theta/gamma/a/w0 refit on the other years (AW setup, x0 = full fit), P_g's k_g,b_g refit by Bernoulli
maximum likelihood on the other years, both evaluated on the left-out year. Metrics of the manuscript's
validation paragraph on storm rows (w>=18): Spearman, ratio of liability-weighted totals, ratios by wind
class and by crop group, share of the 20 largest recorded county-months predicted within a factor of two;
plus the same for H tiers. Writes ps_vs_s_loyo.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AW = M / "AW_did_H"
src = open(AW / "run_did_H.py").read().split("exec(open(AB")[0]
o = {"__name__": "x", "__file__": str(AW / "run_did_H.py")}; exec(compile(src, str(AW / "run_did_H.py"), "exec"), o)
p, cfg, Hcore, fit, xf = o["p"], o["cfg"], o["Hcore"], o["fit"], o["xf"]
G = sorted(p.group.unique()); gi = p.g.values; y = (p.d_w.values > 0).astype(float)
def Sstar(x, df): th, gamma = np.exp(x[:8]), np.exp(x[8]); return th[df.g.values] * df.phi.values ** gamma * Hcore(x, cfg, df.w.values, df.r_t.values, df.r.values, df.storm.values)
def nll(z, e, yy, g):
    k = np.exp(z[g]); b = 1 / (1 + np.exp(-z[8 + g])); P = np.clip(1 - (1 - b) * np.exp(-k * e), 1e-6, 1 - 1e-6); return -float(np.sum(yy * np.log(P) + (1 - yy) * np.log(1 - P)))
S = np.full(len(p), np.nan); P = np.full(len(p), np.nan)
for yr in sorted(p.year.unique()):
    tr, te = (p.year != yr).values, (p.year == yr).values
    x_ = fit(p[tr], cfg, x0=xf); e_tr, e_te = Sstar(x_, p[tr]), Sstar(x_, p[te]); S[te] = 1 - np.exp(-e_te)
    z = minimize(nll, np.r_[np.zeros(8), np.full(8, -2.5)], args=(e_tr, y[tr], gi[tr]), method="L-BFGS-B").x
    k = np.exp(z[gi[te]]); b = 1 / (1 + np.exp(-z[8 + gi[te]])); P[te] = 1 - (1 - b) * np.exp(-k * e_te)
    print(yr, flush=True)
d = p.d_w.values; w = p.liability.values; PS = P * S
def ratio(pred, m): return round(float(np.sum(w[m] * pred[m]) / max(np.sum(w[m] * d[m]), 1e-9)), 3)
def block(pred, m):
    r = {"n": int(m.sum()), "spearman": round(float(spearmanr(pred[m], d[m])[0]), 3), "ratio": ratio(pred, m)}
    bins = [(18, 25), (25, 33), (33, 42), (42, 999)]; r["ratio_by_wind"] = {f"{a}-{b}": ratio(pred, m & (p.w.values >= a) & (p.w.values < b)) for a, b in bins}
    r["ratio_by_group"] = {g: ratio(pred, m & (p.group.values == g)) for g in G if g != "sugarcane"}
    top = np.argsort(-(w * d) * m)[:20]; r["top20_within_2x"] = round(float(np.mean([(0.5 <= pred[i] / d[i] <= 2.0) for i in top])), 2)
    return r
out = {"note": "LOYO; S refit per fold (theta, gamma, a, w0), P refit per fold (k_g, b_g); P x S uses both", "rows": int(len(p))}
for name, m in [("storm_w18", p.w.values >= 18), ("H_1_2", (p.Hidx.values >= 1) & (p.Hidx.values < 2)), ("H_2_4", (p.Hidx.values >= 2) & (p.Hidx.values < 4)), ("H_ge4", p.Hidx.values >= 4), ("all", np.ones(len(p), bool))]:
    out[name] = {"S": block(S, m), "PS": block(PS, m), "mean_P": round(float(np.average(P[m], weights=w[m])), 3), "share_d_pos": round(float(np.average(y[m], weights=w[m])), 3)}
    print(name, json.dumps(out[name]))
json.dump(out, open(HERE / "ps_vs_s_loyo.json", "w"), indent=1); print("DONE")
