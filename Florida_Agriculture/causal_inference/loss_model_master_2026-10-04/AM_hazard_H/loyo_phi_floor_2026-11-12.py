"""Review item 33 (2026-11-12): the yield-vulnerability comparison of Table 7 (floor 0.02 against establishment-cost fractions) scored in the same leave-one-year-out harness as final_loyo_metrics.py, so that every number of the loss-model validation comes from one harness and one model (v2.1 after the AU refit). Floor 0.02 = pre-AU U1 pheno_w from AU_phi0_adoption/pre_phi0_backup (the live U1 table was refitted after AU and carries the new phi); establishment-cost = current pilot_v5 storm-day table. Writes loyo_phi_floor_2026-11-12.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
src = open(HERE / "fit_H.py").read()
src = src.replace('w0 = cfg["w0"] if cfg["w0"] is not None else 10 + 15 / (1 + np.exp(-x[10]))', 'w0 = cfg["w0"] if cfg["w0"] is not None else cfg.get("w0lo", 10) + (25 - cfg.get("w0lo", 10)) / (1 + np.exp(-x[10]))')
head = src.split("# daily inputs for crop-free external checks")[0]
ns = {"__name__": "x", "__file__": str(HERE / "fit_H.py")}; exec(compile(head, str(HERE / "fit_H.py"), "exec"), ns)
p, fit, S_of = ns["p"], ns["fit"], ns["S_of"]; GROUPS = ns["GROUPS"]
u = pd.read_csv(M / "AU_phi0_adoption/pre_phi0_backup/U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "pheno_w"]).rename(columns={"pheno_w": "pheno_w_u1"})
u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u = u.drop_duplicates(["county_code", "group", "loss_ym"])
p = p.merge(u, on=["county_code", "group", "loss_ym"], how="left")
PHI = {"floor_0.02": p.pheno_w_u1.fillna(1.0).clip(0.02, 1).values, "establishment_cost": p.phi.values}
print("rows", len(p), "phi differs on", int((PHI["floor_0.02"] != PHI["establishment_cost"]).sum()), "rows", flush=True)
cfg = dict(rain="mult", rho=2.0, w0=None, w0lo=0.0); st = (p.w >= 18).values; w = p.liability.values; o = p.d_w.values; res = {}
for name, phi in PHI.items():
    p["phi"] = phi; pred = np.full(len(p), np.nan)
    for yr in sorted(p.year.unique()):
        tr, te = p.year != yr, p.year == yr; x = fit(p[tr], cfg); pred[te.values] = S_of(x, cfg, p[te])
    r = {"n_storm_rows": int(st.sum()), "storm_spearman": round(float(spearmanr(pred[st], o[st])[0]), 3), "pooled_ratio": round(float((pred[st] * w[st]).sum() / (o[st] * w[st]).sum()), 3)}
    bins = pd.cut(p.w, [18, 25, 33, 42, 100], right=False)
    r["wind_bins"] = {str(b): round(float((pred[m] * w[m]).sum() / max((o[m] * w[m]).sum(), 1)), 2) for b, idx in bins.groupby(bins, observed=True).groups.items() for m in [np.array([p.index.get_loc(i) for i in idx])]}
    r["groups"] = {g: round(float((pred[st & (p.group == g).values] * w[st & (p.group == g).values]).sum() / max((o[st & (p.group == g).values] * w[st & (p.group == g).values]).sum(), 1)), 2) for g in GROUPS}
    cm = p.assign(pred=pred).groupby(["county_code", "loss_ym"]).apply(lambda g: pd.Series({"obs": (g.d_w * g.liability).sum(), "pred": (g.pred * g.liability).sum()})).reset_index()
    top = cm.sort_values("obs", ascending=False).head(20); r["top20_within_2x"] = round(float((top.pred / top.obs).between(0.5, 2).mean()), 2)
    res[name] = r; print(name, json.dumps(r), flush=True)
json.dump(res, open(HERE / "loyo_phi_floor_2026-11-12.json", "w"), indent=1); print("DONE")
