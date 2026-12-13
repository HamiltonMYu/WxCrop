#!/usr/bin/env python3
"""Why AN_assessment/ps_vs_s_loyo.json says top20_within_2x = 0.90 and AM_hazard_H/final_loyo_metrics.json says 0.85.
Two differences: (1) the per-fold start, AN starts from the full-data fit xf, AM from the default start; (2) the top-20 set,
AN takes the 20 largest rows (county x crop group x month), AM sums the crop groups into county-months first.
This script runs both starts and scores both definitions on the same leave-one-year-out predictions."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AW = M / "AW_did_H"
src = open(AW / "run_did_H.py").read().split("# ---- permutation")[0] if "# ---- permutation" in open(AW / "run_did_H.py").read() else open(AW / "run_did_H.py").read()
o = {"__name__": "x", "__file__": str(AW / "run_did_H.py")}; exec(compile(src, str(AW / "run_did_H.py"), "exec"), o)
p, cfg, Hcore, fit, xf = o["p"], o["cfg"], o["Hcore"], o["fit"], o["xf"]
def Sstar(x, df): th, gamma = np.exp(x[:8]), np.exp(x[8]); return th[df.g.values] * df.phi.values ** gamma * Hcore(x, cfg, df.w.values, df.r_t.values, df.r.values, df.storm.values)
d = p.d_w.values; w = p.liability.values; st = p.w.values >= 18
def loyo(x0):
    S = np.full(len(p), np.nan)
    for yr in sorted(p.year.unique()):
        tr, te = (p.year != yr).values, (p.year == yr).values; x_ = fit(p[tr], cfg, x0=x0); S[te] = 1 - np.exp(-Sstar(x_, p[te]))
    return S
def top20_rows(S):
    top = np.argsort(-(w * d) * st)[:20]; return round(float(np.mean([(0.5 <= S[i] / d[i] <= 2.0) for i in top])), 2)
def top20_county_months(S):
    cm = p.assign(pred=S)[st].groupby(["county_code", "loss_ym"]).apply(lambda g: pd.Series({"obs": (g.d_w * g.liability).sum(), "pred": (g.pred * g.liability).sum()})).reset_index()
    top = cm.sort_values("obs", ascending=False).head(20); return round(float((top.pred / top.obs).between(0.5, 2).mean()), 2), top.assign(ratio=(top.pred / top.obs).round(2))[["county_code", "loss_ym", "ratio"]].to_dict("records")
out = {}
for name, x0 in [("start_full_fit_AN", xf), ("start_default_AM", None)]:
    S = loyo(x0); cmv, cmtop = top20_county_months(S)
    out[name] = {"top20_rows_within_2x": top20_rows(S), "top20_county_months_within_2x": cmv, "county_month_top20": cmtop,
                 "storm_spearman": round(float(pd.Series(S[st]).corr(pd.Series(d[st]), method="spearman")), 3), "pooled_ratio": round(float((S[st] * w[st]).sum() / (d[st] * w[st]).sum()), 3)}
    print(name, {k: v for k, v in out[name].items() if k != "county_month_top20"}, flush=True)
json.dump(out, open(HERE / "top20_definition_check_2026-11-13.json", "w"), indent=1)
