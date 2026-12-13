"""Pipeline check before any v2 number: with the parameter set and phenology table of 2026-10-11 (pre-AU), does the WxCrop copy of the harness give back eval_daily.json?"""
import json, sys
import numpy as np, pandas as pd
import v2_common as V
C = V.load("pre_AU"); L = V.load_labels(C); W = V.sources(C); old = json.load(open(V.HERE / "eval_daily.json")); out = {"params": C["P"], "phenology": C["ph_path"], "sources": {}}
for name in ("era5_only", "hurdat_daily", "ofcl_analysis", "strict_lead_0", "strict_lead_24", "strict_lead_72", "ofcl_lead_48"):
    r = V.external(C, L, V.S_daily(C, W[name])); o = old[name]; out["sources"][name] = {k: {"v1_json": o[k], "rerun": r[k]} for k in ("ufifas_concord", "nass_spearman", "TC_auc", "rma_storm_spearman")}
    print(name, out["sources"][name], flush=True)
# wind agreement with best track, analysis chain, v1 definition (best track >= 15 m/s, missing forecast rows = 0)
D = C["D"]; Hd = D[D.source == "hurdat"].groupby(["storm_id", "county_code"]).w_p90.max(); tl = D[D.source == "analysis"]; ss = set(tl.storm_id); sc = tl.groupby(["storm_id", "county_code"]).w_p90.max()
h = Hd[[i[0] in ss for i in Hd.index]]; x = sc.reindex(h.index).fillna(0.0); m = h >= 15
out["agreement_analysis"] = {"n_storm_county": {"v1_json": old["agreement_with_best_track"]["analysis"]["n_storm_county"], "rerun": int(m.sum())}, "MAE_ofcl": {"v1_json": old["agreement_with_best_track"]["analysis"]["MAE_ofcl"], "rerun": round(float((h[m] - x[m]).abs().mean()), 2)}}
print(out["agreement_analysis"]); json.dump(out, open(V.HERE / "v1_reproduce_check.json", "w"), indent=1, default=float)
