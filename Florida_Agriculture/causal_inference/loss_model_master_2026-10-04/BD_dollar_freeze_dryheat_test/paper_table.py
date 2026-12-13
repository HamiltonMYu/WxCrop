#!/usr/bin/env python3
"""Numbers of the manuscript's supplementary table 'Dollar conversion against recorded payouts for the three hazards' and of the Discussion sentence,
from the unit tables of dollar_test.py (freeze, dry heat) and AN_assessment/assessment_vs_rma_all_storm_county_months_v4.csv (hurricane). Output paper_table.json, paper_table.md."""
import json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
T = {"hurricane": pd.read_csv(HERE.parent / "AN_assessment/assessment_vs_rma_all_storm_county_months_v4.csv").rename(columns={"exp_ins": "pred"}).fillna({"pred": 0.0, "obs": 0.0}),
     "freeze": pd.read_csv(HERE / "freeze_county_month.csv"), "dry_heat": pd.read_csv(HERE / "dryheat_county_season.csv")}
UNIT = {"hurricane": "county-months with H at or above the elevated tier", "freeze": "all county-months of November to March", "dry_heat": "all county-seasons of April to September"}
out = {}
for k, t in T.items():
    big = t[t.obs > 1e5]; r = big.pred / big.obs; el = t[t.tier != "baseline"]
    out[k] = {"units": UNIT[k], "n_units": len(t), "n_obs_gt_100k": len(big), "within_10x": [int(((r >= 0.1) & (r <= 10)).sum()), float(((r >= 0.1) & (r <= 10)).mean())], "within_5x": [int(((r >= 0.2) & (r <= 5)).sum()), float(((r >= 0.2) & (r <= 5)).mean())],
              "within_2x": [int(((r >= 0.5) & (r <= 2)).sum()), float(((r >= 0.5) & (r <= 2)).mean())], "median_ratio": float(r.median()), "n_elevated_or_above": len(el), "n_elevated_with_recorded_payout": int((el.obs > 0).sum()),
              "share_elevated_with_recorded_payout": float((el.obs > 0).mean()), "sum_pred_elevated_usd": float(el.pred.sum()), "sum_obs_elevated_usd": float(el.obs.sum()), "ratio_of_totals_elevated": float(el.pred.sum() / el.obs.sum())}
    pb = el[el.pred > 1e5]; r2 = pb.pred / pb.obs.where(pb.obs > 0); out[k]["pred_gt_100k_and_elevated"] = {"n": len(pb), "no_recorded_payout": int((pb.obs <= 0).sum()), "within_10x": [int(((r2 >= 0.1) & (r2 <= 10)).sum()), float(((r2 >= 0.1) & (r2 <= 10)).sum() / len(pb))]}
json.dump(out, open(HERE / "paper_table.json", "w"), indent=1)
rows = [("Units with a recorded payout above US$100,000", lambda v: f"{v['n_obs_gt_100k']}"), ("Predicted within a factor of 10", lambda v: f"{100*v['within_10x'][1]:.0f}%"), ("Predicted within a factor of 5", lambda v: f"{100*v['within_5x'][1]:.0f}%"),
        ("Predicted within a factor of 2", lambda v: f"{100*v['within_2x'][1]:.0f}%"), ("Median of predicted over recorded", lambda v: f"{v['median_ratio']:.2f}"), ("Units at or above the elevated tier", lambda v: f"{v['n_elevated_or_above']:,}"),
        ("of which with a recorded payout", lambda v: f"{100*v['share_elevated_with_recorded_payout']:.0f}%"), ("Ratio of totals, predicted over recorded", lambda v: f"{v['ratio_of_totals_elevated']:.2f}")]
md = ["| | hurricane | freeze | dry heat |", "|---|---|---|---|"] + [f"| {n} | " + " | ".join(f(out[k]) for k in T) + " |" for n, f in rows]
(HERE / "paper_table.md").write_text("\n".join(md) + "\n"); print("\n".join(md)); print({k: (round(v["within_10x"][1], 4), round(v["within_5x"][1], 4), round(v["within_2x"][1], 4), round(v["median_ratio"], 4), round(v["ratio_of_totals_elevated"], 4), round(v["share_elevated_with_recorded_payout"], 4)) for k, v in out.items()})
