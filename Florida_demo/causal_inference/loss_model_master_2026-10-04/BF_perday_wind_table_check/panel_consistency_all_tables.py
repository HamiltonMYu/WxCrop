"""Which daily table reproduces the quantity the loss model was fitted on (2026-12-09)? The fitting panel holds, for a storm county-month, the storm's county wind and the
month's largest daily rain. For each daily table: the county-month maximum of daily H against the H of the panel, on the storm rows of the panel. This criterion uses no
loss record and no outside record. Deployed parameters. Writes panel_consistency_all_tables.json. Reads only."""
import json, sys, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; sys.path.insert(0, str(M / "AT_nhc_forecast_test")); import v2_common as V
C = V.load("deployed"); dates, cs = C["dates"], C["cs"]
src = open(AH / "fit_new_S.py").read(); ns = {"__name__": "x", "__file__": str(AH / "fit_new_S.py")}; exec(compile(src.split("# ---------- model")[0], str(AH / "fit_new_S.py"), "exec"), ns); p = ns["p"]
p = p[p.w > 0].drop_duplicates(["county_code", "loss_ym"]).copy(); p["H_panel"] = (np.maximum(p.w - C["w0"], 0) / 15) ** C["rho"] * np.exp(C["a"] * p.r_t)
T = {"deployed": np.load(AH / "daily_H_hazard_2004_2024.npz", allow_pickle=True)["H"]} | {k: np.load(HERE / f"perday_{f}_2004_2024.npz", allow_pickle=True)["H"] for k, f in
     (("perday_own_rain", "table"), ("perday_both_neighbours", "passrain_table"), ("perday_day_before", "prevrain_table"), ("perday_day_before_while_rising", "prevrise_table"))}
tier = lambda h: np.digitize(h, V.H_TIERS); out = {"storm_county_months": int(len(p))}
for name, H in T.items():
    Hm = pd.DataFrame(H.astype(float), index=dates.strftime("%Y-%m"), columns=cs).groupby(level=0).max().stack().rename("H_month").reset_index(); Hm.columns = ["loss_ym", "county_code", "H_month"]
    q = p.merge(Hm, on=["loss_ym", "county_code"], how="inner"); big = (q.H_panel >= 1) | (q.H_month >= 1); lr = np.log((q.H_month[big] + 0.05) / (q.H_panel[big] + 0.05))
    out[name] = {"rows_either_ge_1": int(big.sum()), "spearman": round(float(spearmanr(q.H_panel[big], q.H_month[big])[0]), 4), "same_tier": round(float((tier(q.H_panel[big]) == tier(q.H_month[big])).mean()), 4),
                 "month_below_panel_tier": round(float((tier(q.H_month[big]) < tier(q.H_panel[big])).mean()), 4), "month_above_panel_tier": round(float((tier(q.H_month[big]) > tier(q.H_panel[big])).mean()), 4),
                 "mean_abs_log_ratio": round(float(np.abs(lr).mean()), 4), "mean_log_ratio": round(float(lr.mean()), 4), "sum_H_month_over_sum_H_panel": round(float(q.H_month[big].sum() / q.H_panel[big].sum()), 4)}
    print(name, out[name])
json.dump(out, open(HERE / "panel_consistency_all_tables.json", "w"), indent=1)
