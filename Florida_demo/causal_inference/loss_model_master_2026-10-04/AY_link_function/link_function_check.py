"""Post-hoc (2026-11-10). Does the bounded link of the loss fraction matter?
For each hazard the adopted product S*_g (theta_g * phi_g^gamma * index, with the adopted modifiers)
is kept and only the link f(S*) is exchanged among three curves with f(0)=0, f'(0)=1, f(inf)=1:
  exp        1 - e^{-x}        (adopted)
  hyperbolic x / (1 + x)
  logistic   tanh(x/2) = 2/(1+e^{-x}) - 1
All parameters are refit for each link, leave-one-year-out over 2004-2024, scored as in each hazard's
own fit script (Spearman on exposed rows, ratio of predicted to recorded totals).
Hurricane: AW_did_H/run_did_H.py setup (AM fit_H.py H4 form, w0 free on (0,25)); storm rows w >= 18.
Freeze:    AO_freeze/fit_prism_line.py, adopted form F_agmean with z_TCC multiplier; rows F > 0.
Dry heat:  AP_drought_heat/finalize_v3.py structure C (D_phimean + c*F30, rho, heat multiplier); rows exposed.
Writes link_function_check.json. Nothing else is touched."""
import json, sys, time, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
LINKS = {"exp": lambda e: 1 - np.exp(-e), "hyperbolic": lambda e: e / (1 + e), "logistic": lambda e: np.tanh(e / 2)}
out = {"links": {"exp": "1-exp(-x)", "hyperbolic": "x/(1+x)", "logistic": "tanh(x/2)"}}
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

# ---------------- hurricane
AW = M / "AW_did_H"; src = open(AW / "run_did_H.py").read().split("exec(open(AB")[0]
o = {"__name__": "x", "__file__": str(AW / "run_did_H.py")}; exec(compile(src, str(AW / "run_did_H.py"), "exec"), o)
inner = o["ns"]; p, cfg, Hcore, fit, metrics = o["p"], o["cfg"], o["Hcore"], o["fit"], inner["metrics"]
def eta_h(x, cfg, df): th, gamma = np.exp(x[:8]), np.exp(x[8]); return th[df.g.values] * df.phi.values ** gamma * Hcore(x, cfg, df.w.values, df.r_t.values, df.r.values, df.storm.values)
res = {}
for name, f in LINKS.items():
    inner["S_of"] = lambda x, cfg, df, f=f: f(eta_h(x, cfg, df))
    xf = fit(p, cfg); pred = np.full(len(p), np.nan)
    for yr in sorted(p.year.unique()):
        tr, te = (p.year != yr).values, (p.year == yr).values; pred[te] = inner["S_of"](fit(p[tr], cfg, x0=xf), cfg, p[te])
    m = metrics(p, pred); th = np.exp(xf[:8]); gl = sorted(p.group.unique())
    res[name] = {"loyo": m, "theta": {g: round(float(th[i]), 4) for i, g in enumerate(gl)}, "gamma": round(float(np.exp(xf[8])), 3)}; log("hurricane", name, m)
out["hurricane"] = {"rows": int(len(p)), "exposed": int((p.w >= 18).sum()), "by_link": res}

# ---------------- freeze
AO = M / "AO_freeze"; src = open(AO / "fit_prism_line.py").read().split('out = {"stormevents_auc": det}')[0]
o = {"__name__": "x", "__file__": str(AO / "fit_prism_line.py")}; exec(compile(src, str(AO / "fit_prism_line.py"), "exec"), o)
w, ex = o["panel"]("F_agmean"); loyo, metrics, GROUPS = o["loyo"], o["metrics"], o["GROUPS"]
def eta_f(x, df, mods): th, gamma = np.exp(x[:8]), np.exp(x[8]); mult = np.exp(sum(x[9 + j] * df[m].values for j, m in enumerate(mods))) if mods else 1.0; return th[df.g.values] * df.phi.values ** gamma * df.F.values ** 2 * mult
res = {}
for name, f in LINKS.items():
    o["S_of"] = lambda x, df, mods, f=f: f(eta_f(x, df, mods))
    pred = loyo(w, ["z_TCC"]); m = metrics(w, ex, pred); xf = o["fit"](w, ["z_TCC"])
    res[name] = {"loyo": m, "theta": {g: round(float(np.exp(xf[i])), 4) for i, g in enumerate(GROUPS)}, "gamma": round(float(np.exp(xf[8])), 3), "c_tcc": round(float(xf[9]), 3)}; log("freeze", name, m)
out["freeze"] = {"rows": int(len(w)), "exposed": int(ex.sum()), "form": "F_agmean squared, z_TCC multiplier", "by_link": res}

# ---------------- dry heat
AP = M / "AP_drought_heat"; src = open(AP / "finalize_v3.py").read().split("xf = fit(w)")[0]
o = {"__name__": "x", "__file__": str(AP / "finalize_v3.py")}; exec(compile(src, str(AP / "finalize_v3.py"), "exec"), o)
w, ex, fit, GROUPS = o["w"], o["ex"], o["fit"], o["GROUPS"]
def eta_d(x, df): th, rho, c, c2 = np.exp(x[:8]), np.exp(x[8]), np.exp(x[9]), x[10]; return th[df.g.values] * np.maximum(df.D_phimean.values + c * df.F30.values, 0) ** rho * np.exp(c2 * df.z_H30.values)
from scipy.stats import spearmanr
res = {}
for name, f in LINKS.items():
    o["S_of"] = lambda x, df, f=f: f(eta_d(x, df))
    xf = fit(w); pred = np.full(len(w), np.nan)
    for yr in sorted(w.year.unique()):
        tr, te = (w.year != yr).values, (w.year == yr).values; pred[te] = o["S_of"](fit(w[tr], x0=xf), w[te])
    m = {"spearman_exposed": round(float(spearmanr(pred[ex], w.d[ex])[0]), 3), "ratio": round(float((pred[ex] * w.liability[ex]).sum() / (w.d[ex] * w.liability[ex]).sum()), 3)}
    for g in ("peanut", "cotton", "grain_oilseed"):
        mm = ex & (w.group == g).values; m[g] = round(float(spearmanr(pred[mm], w.d[mm])[0]), 3)
    res[name] = {"loyo": m, "theta": {g: round(float(np.exp(xf[i])), 4) for i, g in enumerate(GROUPS)}, "rho": round(float(np.exp(xf[8])), 3)}; log("dryheat", name, m)
out["dry_heat"] = {"rows": int(len(w)), "exposed": int(ex.sum()), "form": "structure C of finalize_v3", "by_link": res}
json.dump(out, open(HERE / "link_function_check.json", "w"), indent=1, default=float); log("DONE")
