"""Design-based check for the freeze line (AB counterpart): TWFE with county x crop-group and loss-month FE on the FL winter panel; continuous/binned dose Fz_C (sqrt of F^2 e^{c z}); event study around months with Fz_C >= 4.8; cluster by year. Identification comes from cross-county variation in F within the same month (month FE absorbs statewide shocks)."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AB = M / "AB_did_causal"
exec(open(AB / "run_did.py").read().split("# ---------- two-way FE + cluster SE")[1].split("SAMPLES = ")[0])   # demean, fe_reg
P = json.load(open(HERE / "fit_freeze_layer.json"))["params"]; c, mu, sd = P["tcc_coef"], P["tcc_mean"], P["tcc_sd"]
w = pd.read_csv(HERE / "panel_prism_winter.csv.gz", dtype={"county_code": str}); w["county_code"] = w.county_code.str.zfill(3)
w["Fz"] = w.F * np.exp(c * ((w.TCC.fillna(mu) - mu) / sd) / 2); w["unit"] = w.county_code + "_" + w.group; w["time"] = w.loss_ym; w["cl"] = w.year.astype(str)
# within-month variation check
v_tot = w.Fz.var(); v_within = w.groupby("loss_ym").Fz.transform(lambda x: x - x.mean()).var(); print("Fz variance within month / total: %.2f (share of county-months with Fz>0 that are in months where >50 counties exposed: %.2f)" % (v_within / v_tot, (w[w.Fz > 0].groupby("loss_ym").county_code.transform("nunique") > 50).mean()))
bins = [-1e-9, 1e-9, 1.3, 4.8, 6.2, 99]; labs = ["z0", "z0_1.3", "z1.3_4.8", "z4.8_6.2", "z6.2p"]; dd = pd.get_dummies(pd.cut(w.Fz, bins, labels=labs), dtype=float).drop(columns="z0"); w = pd.concat([w, dd], axis=1)
f = lambda r: {x: f"{v['beta']:+.4f} [{v['ci'][0]:+.4f},{v['ci'][1]:+.4f}]" for x, v in r.items() if isinstance(v, dict)}
out = {}
out["dose_response_d_f"] = fe_reg(w, "d_f", list(dd.columns), True); print("dose-response (TWFE county x group + month, cluster year):", f(out["dose_response_d_f"]))
w["T"] = (w.Fz >= 4.8).astype(float); out["ATT_T_ge_4.8"] = fe_reg(w, "d_f", ["T"], True); print("ATT Fz>=4.8:", f(out["ATT_T_ge_4.8"]))
for g in ("citrus", "vegetable", "other_fruit"):
    s = w[w.group == g].copy(); out[f"dose_{g}"] = fe_reg(s, "d_f", list(dd.columns), True); print(g, f(out[f"dose_{g}"]))
# event study: leads/lags of T within unit (months are consecutive within winter; use calendar month index)
w = w.sort_values(["unit", "loss_ym"]).reset_index(drop=True); w["t_idx"] = pd.to_datetime(w.loss_ym).dt.year * 12 + pd.to_datetime(w.loss_ym).dt.month
for k in range(-3, 4): w[f"L{k}"] = 0.0
for unit, g_ in w.groupby("unit"):
    tr = g_.t_idx[g_["T"] == 1].values
    if len(tr) == 0: continue
    ti = g_.t_idx.values
    for k in range(-3, 4): w.loc[g_.index, f"L{k}"] = np.isin(ti, tr + k).astype(float)
out["event_study"] = fe_reg(w, "d_f", [f"L{k}" for k in range(-3, 4)], True); print("event study:", {k: round(v["beta"], 4) for k, v in out["event_study"].items() if k.startswith("L")}); print("  pre-period CIs:", {k: [round(x, 4) for x in v["ci"]] for k, v in out["event_study"].items() if k in ("L-3", "L-2", "L-1")})
# model-implied vs design: same regression with model S (LOYO-free full fit) as outcome
th = np.array([P["theta"][g] for g in ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]]); gamma = P["gamma"]
w["S_model"] = 1 - np.exp(-th[w.g.values] * w.phi.values ** gamma * w.Fz.values ** 2)
out["model_implied_ATT"] = fe_reg(w, "S_model", ["T"], True); print("model-implied ATT (S_model as outcome):", f(out["model_implied_ATT"]), "vs design", f(out["ATT_T_ge_4.8"]))
json.dump(out, open(HERE / "did_freeze.json", "w"), indent=1, default=float); print("DONE")
