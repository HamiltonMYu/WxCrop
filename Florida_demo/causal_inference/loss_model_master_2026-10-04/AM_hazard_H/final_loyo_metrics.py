"""Leave-one-year-out metrics of the adopted model (H4b dynamic-pressure H with crop-group theta, current phenology phi incl. establishment-cost floor), computed as in AH_new_S/fit_new_S.py metrics: storm county-months (county wind >= 18 m/s), pooled and by wind class and crop group, top-20 recorded county-months within 2x. Writes final_loyo_metrics.json."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent
src = open(HERE / "fit_H.py").read()
src = src.replace('w0 = cfg["w0"] if cfg["w0"] is not None else 10 + 15 / (1 + np.exp(-x[10]))', 'w0 = cfg["w0"] if cfg["w0"] is not None else cfg.get("w0lo", 10) + (25 - cfg.get("w0lo", 10)) / (1 + np.exp(-x[10]))')
head = src.split("# daily inputs for crop-free external checks")[0]
ns = {"__name__": "x", "__file__": str(HERE / "fit_H.py")}; exec(compile(head, str(HERE / "fit_H.py"), "exec"), ns)
p, fit, S_of, unpack = ns["p"], ns["fit"], ns["S_of"], ns["unpack"]; GROUPS = ns["GROUPS"]
cfg = dict(rain="mult", rho=2.0, w0=None, w0lo=0.0)
pred = np.full(len(p), np.nan)
for yr in sorted(p.year.unique()):
    tr, te = p.year != yr, p.year == yr; x = fit(p[tr], cfg); pred[te.values] = S_of(x, cfg, p[te])
st = (p.w >= 18).values; w = p.liability.values; o = p.d_w.values
res = {"n_panel": int(len(p)), "n_storm_rows": int(st.sum()),
       "storm_spearman": round(float(spearmanr(pred[st], o[st])[0]), 3),
       "pooled_ratio": round(float((pred[st] * w[st]).sum() / (o[st] * w[st]).sum()), 3)}
bins = pd.cut(p.w, [18, 25, 33, 42, 100], right=False)
res["wind_bins"] = {str(b): round(float((pred[m] * w[m]).sum() / max((o[m] * w[m]).sum(), 1)), 2) for b, m in bins.groupby(bins, observed=True).groups.items() for m in [np.array([p.index.get_loc(i) for i in m])]}
res["groups"] = {g: round(float((pred[st & (p.group == g).values] * w[st & (p.group == g).values]).sum() / max((o[st & (p.group == g).values] * w[st & (p.group == g).values]).sum(), 1)), 2) for g in GROUPS}
cm = p.assign(pred=pred).groupby(["county_code", "loss_ym"]).apply(lambda g: pd.Series({"obs": (g.d_w * g.liability).sum(), "pred": (g.pred * g.liability).sum()})).reset_index()
top = cm.sort_values("obs", ascending=False).head(20); res["top20_within_2x"] = round(float((top.pred / top.obs).between(0.5, 2).mean()), 2)
json.dump(res, open(HERE / "final_loyo_metrics.json", "w"), indent=1); print(json.dumps(res, indent=1)); print("DONE")
