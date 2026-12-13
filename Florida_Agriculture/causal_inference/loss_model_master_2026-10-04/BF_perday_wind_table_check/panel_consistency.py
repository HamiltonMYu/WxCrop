"""Second part of the check (2026-12-08): the parameters are fitted on the county-month panel, where each storm row holds the storm's county wind and the month's rain term.
Which daily table gives a county-month maximum of H closest to the H of the fitting panel? Deployed parameters, storm rows of the panel (w > 0), one row per county-month. Reads only."""
import json, sys, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; sys.path.insert(0, str(M / "AT_nhc_forecast_test")); import v2_common as V
C = V.load("deployed"); dates, cs = C["dates"], C["cs"]
src = open(AH / "fit_new_S.py").read(); ns = {"__name__": "x", "__file__": str(AH / "fit_new_S.py")}; exec(compile(src.split("# ---------- model")[0], str(AH / "fit_new_S.py"), "exec"), ns); p = ns["p"]
p = p[p.w > 0].drop_duplicates(["county_code", "loss_ym"]).copy(); p["H_panel"] = (np.maximum(p.w - C["w0"], 0) / 15) ** C["rho"] * np.exp(C["a"] * p.r_t)
zo = np.load(AH / "daily_S_storm_2004_2024.npz", allow_pickle=True); hd = C["D"][C["D"].source == "hurdat"]
tables = {"deployed": zo["w_day"].astype(float), "perday": V.w_daily(C, hd[hd.w_p90 > 0])}
tier = lambda h: np.digitize(h, V.H_TIERS); out = {"storm_county_months": int(len(p))}
for name, w in tables.items():
    Hm = pd.DataFrame(V.H_daily(C, w), index=dates.strftime("%Y-%m"), columns=cs).groupby(level=0).max().stack().rename("H_month").reset_index(); Hm.columns = ["loss_ym", "county_code", "H_month"]
    q = p.merge(Hm, on=["loss_ym", "county_code"], how="inner"); big = (q.H_panel >= 1) | (q.H_month >= 1)
    out[name] = {"rows": int(len(q)), "spearman": round(float(spearmanr(q.H_panel, q.H_month)[0]), 4), "rows_either_ge_1": int(big.sum()), "spearman_either_ge_1": round(float(spearmanr(q.H_panel[big], q.H_month[big])[0]), 4),
                 "same_tier_either_ge_1": round(float((tier(q.H_panel[big]) == tier(q.H_month[big])).mean()), 4), "median_abs_diff_either_ge_1": round(float(np.median(np.abs(q.H_panel[big] - q.H_month[big]))), 4),
                 "median_ratio_month_over_panel_either_ge_1": round(float(np.median((q.H_month[big] + 1e-9) / (q.H_panel[big] + 1e-9))), 4), "n_ge_2_panel_and_month": [int((q.H_panel >= 2).sum()), int((q.H_month >= 2).sum())]}
    print(name, out[name])
json.dump(out, open(HERE / "panel_consistency.json", "w"), indent=1); print("DONE")
