"""Design-based check for the hurricane index H (AB counterpart with treatment on H): TWFE, event study, tier dose-response, by crop group, model-implied ATT. Rules in policy.json."""
import json, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; AB = M / "AB_did_causal"; AMH = M / "AM_hazard_H"
IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02"); AA = M / "AA_noaa_stormevents"
src = open(AMH / "fit_H.py").read()
src = src.replace('w0 = cfg["w0"] if cfg["w0"] is not None else 10 + 15 / (1 + np.exp(-x[10]))', 'w0 = cfg["w0"] if cfg["w0"] is not None else cfg.get("w0lo", 10) + (25 - cfg.get("w0lo", 10)) / (1 + np.exp(-x[10]))')
head = src.split("# daily inputs for crop-free external checks")[0]
ns = {"__name__": "x", "__file__": str(AMH / "fit_H.py")}; exec(compile(head, str(AMH / "fit_H.py"), "exec"), ns)
p, fit, S_of, Hcore, unpack = ns["p"], ns["fit"], ns["S_of"], ns["Hcore"], ns["unpack"]
cfg = dict(rain="mult", rho=2.0, w0=None, w0lo=0.0)
xf = fit(p, cfg); th, gamma, a, w0, rho, c, r0 = unpack(xf, cfg); print("fit w0 %.2f a %.3f gamma %.3f" % (w0, a, gamma))
p["Hidx"] = Hcore(xf, cfg, p.w.values, p.r_t.values, p.r.values, p.storm.values); p["S_model"] = S_of(xf, cfg, p)
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])   # demean, fe_reg
w = p.copy(); w["T_H"] = (w.Hidx >= 2).astype(float); w["T_w"] = (w.w >= 25).astype(float); w["unit"] = w.county_code + "_" + w.group; w["time"] = w.loss_ym; w["cl"] = w.year.astype(str)
print("rows", len(w), "treated T_H", int(w.T_H.sum()), "treated T_w", int(w.T_w.sum()), "overlap", int(((w.T_H == 1) & (w.T_w == 1)).sum()))
w = w.sort_values(["unit", "loss_ym"]).reset_index(drop=True); w["t_idx"] = pd.to_datetime(w.loss_ym).dt.year * 12 + pd.to_datetime(w.loss_ym).dt.month
for k in range(-3, 4): w[f"L{k}"] = 0.0
for unit, g in w.groupby("unit"):
    tr = g.t_idx[g.T_H == 1].values
    if len(tr) == 0: continue
    for k in range(-3, 4): w.loc[g.index, f"L{k}"] = np.isin(g.t_idx.values, tr + k).astype(float)
bins = [-1e-9, 1e-9, 1, 2, 4, 1e9]; labs = ["h0", "h0_1", "h1_2", "h2_4", "h4p"]; dd = pd.get_dummies(pd.cut(w.Hidx, bins, labels=labs), dtype=float).drop(columns="h0"); w2 = pd.concat([w, dd], axis=1)
gd = pd.get_dummies(w.group, prefix="T").astype(float).mul(w.T_H, axis=0); w3 = pd.concat([w, gd], axis=1)
out = {"fit": {"w0": float(w0), "a": float(a), "gamma": float(gamma)}, "n_treated_T_H": int(w.T_H.sum()), "n_treated_T_w": int(w.T_w.sum()), "overlap": int(((w.T_H == 1) & (w.T_w == 1)).sum()),
       "ATT_T_H": fe_reg(w, "d_w", ["T_H"], True), "ATT_T_w_same_rows": fe_reg(w, "d_w", ["T_w"], True),
       "event_study": fe_reg(w, "d_w", [f"L{k}" for k in range(-3, 4)], True), "dose_tiers": fe_reg(w2, "d_w", list(dd.columns), True),
       "ATT_by_group": fe_reg(w3, "d_w", list(gd.columns), True), "model_ATT_T_H": fe_reg(w, "S_model", ["T_H"], True)}
print(json.dumps({k: (v if not isinstance(v, dict) else {x: (y if not isinstance(y, dict) else [round(y["beta"], 4), [round(z, 4) for z in y["ci"]]]) for x, y in v.items()}) for k, v in out.items()}, indent=1))
json.dump(out, open(HERE / "did_H_results.json", "w"), indent=1); print("DONE")
