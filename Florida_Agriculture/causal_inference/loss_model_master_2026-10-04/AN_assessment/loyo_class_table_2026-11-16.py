"""Supplementary Table 3 of the manuscript (2026-11-16): hurricane loss model in years left out of the fit,
by wind class and crop group. Ratios of totals, Spearman and top-20 share are read from ps_vs_s_loyo.json
(storm_w18.S, leave-one-year-out, 2026-11-11). This script adds the row counts and each class's share of
the liability-weighted recorded loss on the same 1,837 storm rows (county x crop group x month, w >= 18).
Writes loyo_class_table_2026-11-16.json."""
import json, numpy as np
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AW = M / "AW_did_H"
src = open(AW / "run_did_H.py").read().split("exec(open(AB")[0]
o = {"__name__": "x", "__file__": str(AW / "run_did_H.py")}; exec(compile(src, str(AW / "run_did_H.py"), "exec"), o)
p = o["p"]; q = p[p.w.values >= 18]
tot = float(np.sum(q.liability * q.d_w)); r = json.load(open(HERE / "ps_vs_s_loyo.json"))["storm_w18"]["S"]
out = {"n_storm_rows": int(len(q)), "spearman": r["spearman"], "ratio": r["ratio"], "top20_within_2x": r["top20_within_2x"], "by_wind": {}, "by_group": {}}
for a, b in [(18, 25), (25, 33), (33, 42), (42, 999)]:
    s = q[(q.w >= a) & (q.w < b)]; out["by_wind"][f"{a}-{b}"] = {"n": int(len(s)), "share_recorded_loss": round(float(np.sum(s.liability * s.d_w) / tot), 3), "ratio": r["ratio_by_wind"][f"{a}-{b}"]}
for g, s in q.groupby("group"):
    out["by_group"][g] = {"n": int(len(s)), "share_recorded_loss": round(float(np.sum(s.liability * s.d_w) / tot), 3), "ratio": r["ratio_by_group"].get(g)}
json.dump(out, open(HERE / "loyo_class_table_2026-11-16.json", "w"), indent=1); print(json.dumps(out, indent=1))
